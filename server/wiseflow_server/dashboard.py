"""Token-authenticated administration for this OSBI server only."""
import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
import re
import secrets
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field

from llm_client import LLMClient
from .control_plane import _active_service
from .dashboard_config import (apply_document, atomic_write, directory, read_document,
                               validate_document)
from .prompts import defaults
from .runtime_config import StoreRegistry

logger = logging.getLogger(__name__)
STATIC = Path(__file__).with_name('static')
COOKIE = 'osbi_server_admin'
READ_ROUTES = re.compile(r'^/v1/(?:channels|ontology/(?:libraries|graph|entity|entities|query|stats|status|batches/status)|ontology/blocks/o_[a-f0-9]{64}|(?:channels|libraries)/[a-z][a-z0-9_-]{0,63}/evidence)$')


class AccessTokenFilter(logging.Filter):
    def filter(self, record):
        if isinstance(record.args, tuple):
            record.args = tuple(re.sub(r'([?&]token=)[^&\s]*', r'\1[redacted]', value)
                                if isinstance(value, str) else value for value in record.args)
        return True


def token_for(settings):
    path = directory(settings) / 'access-token'
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    created = False
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        value = path.read_text(encoding='utf-8').strip()
    else:
        value = secrets.token_urlsafe(32)
        with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
            stream.write(value + '\n')
            stream.flush()
            os.fsync(stream.fileno())
        created = True
    if not re.fullmatch(r'[A-Za-z0-9_-]{32,128}', value):
        raise ValueError('The saved server dashboard access token is invalid')
    return value, created


class ConfigurationPatch(BaseModel):
    model_config = ConfigDict(extra='forbid')
    revision: str = Field(min_length=64, max_length=64)
    models: dict | None = None
    channels: dict | None = None
    schemas: dict | None = None
    prompts: dict | None = None
    clearApiKey: bool = False


class Dashboard:
    def __init__(self, app, settings):
        self.app, self.settings = app, settings
        self.base = settings._dashboard_base or settings
        self.token, created = token_for(settings)
        self.active_requests = 0
        self.applying = False
        self.lock = asyncio.Lock()
        self.ready = asyncio.Event()
        self.ready.set()
        self.clients = []
        pool = getattr(app.state, 'net_services', None)
        self.model_client = pool.client if pool else getattr(app.state, 'model_client', None)
        if pool:
            pool.configuration_guard = self.ready.wait
        for owner in (pool.services.values() if pool else [app.state.service]):
            if getattr(owner, 'batch', None) is not None:
                owner.batch.configuration_guard = self.ready.wait
        access_logger = logging.getLogger('uvicorn.access')
        if not any(isinstance(value, AccessTokenFilter) for value in access_logger.filters):
            access_logger.addFilter(AccessTokenFilter())
        if created:
            logger.warning('OSBI server dashboard first-run access: /dashboard?token=%s (saved in %s)',
                           self.token, directory(settings) / 'access-token')

    async def close(self):
        for client in self.clients:
            await client.close()

    def authorized(self, request):
        value = request.cookies.get(COOKIE, '')
        return bool(value) and hmac.compare_digest(value.encode(), self.token.encode())

    @asynccontextmanager
    async def operation(self):
        if self.applying:
            raise HTTPException(503, 'Server configuration is being applied; retry shortly', headers={'Retry-After': '1'})
        self.active_requests += 1
        try:
            yield
        finally:
            self.active_requests -= 1

    async def scoped_service(self, net=None):
        pool = getattr(self.app.state, 'net_services', None)
        if pool is None:
            if net not in (None, '', 'default'):
                raise HTTPException(404, 'Unknown data network')
            return self.app.state.service
        definitions = await self.app.state.control.definitions()
        identifiers = {value['id'] for value in definitions}
        selected = net or (next(iter(sorted(identifiers))) if identifiers else None)
        if selected not in identifiers:
            raise HTTPException(404, 'Unknown or disabled data network')
        return await pool.get(selected)

    async def networks(self):
        if not hasattr(self.app.state, 'net_services'):
            return [{'id': 'default', 'title': 'Default network'}]
        return [dict(id=value['id'], title=value.get('title') or value.get('name') or value['id'])
                for value in await self.app.state.control.definitions()]

    def revision(self):
        value = [self.base.config_fingerprint, self.base.base_url, self.base.selected_model,
                 self.base.ontology_model, self.base.fallback_model, self.base.api_key,
                 self.base.concurrency, self.base.timeout, self.base.prompts,
                 read_document(self.base)]
        return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def configuration(self):
        return self.configuration_for(self.settings)

    def configuration_for(self, settings):
        templates = defaults()
        libraries = []
        for key, store in settings.config.stores.items():
            text = store.schema_path.read_text(encoding='utf-8')
            libraries.append(dict(id=key, title=store.title, schema=text, schemaId=store.schema_fingerprint))
        return dict(revision=self.revision(),
            models=dict(baseUrl=settings.base_url, selected=settings.selected_model,
                        ontology=settings.ontology_model, fallback=settings.fallback_model,
                        concurrency=settings.concurrency, timeoutSeconds=settings.timeout,
                        keyConfigured=bool(settings.api_key)),
            channels=[dict(id=value.id, title=value.title, schemaRef=value.schema_ref,
                           statement=value.statement, dateWindowDays=value.date_window_days,
                           rules=dict(value.rules)) for value in settings.channels.values()],
            libraries=libraries,
            prompts={key:dict(value=settings.prompts.get(key, value), default=value,
                              overridden=key in settings.prompts) for key, value in templates.items()})

    async def overview(self, net):
        service = await self.scoped_service(net)
        nodes = {key:dict(id=key, name=value.name, observed=False, submissions=0,
                         selected_blocks=0, extracted_blocks=0, capture_failures=0,
                         source_count=0, last_seen=None) for key, value in service.config.nodes.items()}
        for value in await service.metrics.nodes():
            key = value['node_id']
            nodes[key] = dict(nodes.get(key, dict(id=key, name=key)), **value, observed=True)
        libraries = []
        for key, store in service.config.stores.items():
            schema = service.engine(key).schema
            libraries.append(dict(id=key, title=store.title, schemaId=schema.fingerprint,
                classes=len(schema.classes), predicates=len(schema.predicates),
                channels=[c.id for c in service.config.channels_for_store(key)],
                queue=await service.queue.counts(key)))
        batch = await service.batch.status()
        return dict(nodes=list(nodes.values()), libraries=libraries, batch=batch,
                    channels=[dict(id=c.id, title=c.title, schemaRef=c.schema_ref)
                              for c in service.config.channels.values()])

    async def apply(self, patch):
        async with self.lock:
            if patch.revision != self.revision():
                raise HTTPException(409, 'Configuration changed; reload before saving')
            if self.active_requests or self.applying:
                raise HTTPException(409, 'Requests are active; retry after they finish')
            pool = getattr(self.app.state, 'net_services', None)
            services = list(pool.services.values()) if pool else [self.app.state.service]
            if any(value.batch.lock.locked() or (value.batch.task and not value.batch.task.done()) for value in services):
                raise HTTPException(409, 'An ontology batch is active; retry after it finishes')
            document = read_document(self.base)
            document['version'] = 1
            for name in ('models', 'channels', 'schemas', 'prompts'):
                incoming = getattr(patch, name)
                if incoming is None:
                    continue
                current = dict(document.get(name, {}))
                if name == 'models':
                    incoming = dict(incoming)
                    if not incoming.get('apiKey'):
                        incoming.pop('apiKey', None)
                if name == 'channels':
                    for key, fields in incoming.items():
                        if not isinstance(fields, dict):
                            raise HTTPException(422, 'Channel edits must be objects')
                        current[key] = {**current.get(key, {}), **fields}
                else:
                    current.update(incoming)
                document[name] = current
            if patch.clearApiKey:
                document.setdefault('models', {})['apiKey'] = ''
            try:
                validate_document(self.base, document)
                candidate = apply_document(self.base, document)
            except ValueError as error:
                raise HTTPException(422, str(error)) from error
            self.applying = True
            self.ready.clear()
            prior_pool = (pool.settings, pool.client) if pool else None
            client = None
            previous = []
            prior_file = directory(self.base) / 'config.json'
            prior_text = None
            saved = False
            try:
                prior_text = prior_file.read_text(encoding='utf-8') if prior_file.exists() else None
                client = LLMClient(candidate.base_url, candidate.api_key,
                                   concurrency=candidate.concurrency, timeout=candidate.timeout)
                from .ontology_schema import OntologySchema
                from .ontology import ENTITY_PROMPT, RELATION_PROMPT
                texts = {key: document.get('schemas', {}).get(key) or store.schema_path.read_text(encoding='utf-8')
                         for key, store in self.base.config.stores.items()}
                schemas = {key: OntologySchema(text) for key, text in texts.items()}
                candidate = apply_document(self.base, document, write_schemas=True)
                for service in services:
                    previous.append((service, service.settings, service.chat, service.stores,
                        {key:(engine.settings, engine.schema, engine.entity_prompt, engine.relation_prompt)
                         for key, engine in service.ontology_engines.items()}))
                encoded = json.dumps(document, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + '\n'
                atomic_write(prior_file, encoded)
                saved = True
                for service in services:
                    stores = {key:replace(store, graph_path=service.config.stores[key].graph_path)
                              for key, store in candidate.config.stores.items()}
                    config = replace(candidate.config, data_dir=service.settings.data_dir, stores=stores)
                    active = replace(candidate, config=config)
                    service.settings, service.config, service.chat = active, config, client.chat
                    service.stores = service.libraries = StoreRegistry(stores, config.default_store)
                    service.stores.attach_channels(config.channels)
                    service.batch.settings, service.batch.chat = active, client.chat
                    for key, engine in service.ontology_engines.items():
                        engine.settings = replace(active, schema_path=stores[key].schema_path)
                        engine.schema = schemas[key]
                        engine.entity_prompt = active.prompts.get('entities', ENTITY_PROMPT)
                        engine.relation_prompt = active.prompts.get('relations', RELATION_PROMPT)
                    service.query_cache.clear()
                result = self.configuration_for(candidate)
                if pool:
                    pool.settings, pool.client = candidate, client
                self.settings = candidate
                old_client, self.model_client = self.model_client, client
                self.clients.append(client)
                if pool is None:
                    self.app.state.model_client = client
                client = None
                if old_client:
                    try:
                        await old_client.close()
                    except Exception:
                        logger.warning('Previous OSBI model client could not close cleanly')
                    if old_client in self.clients:
                        self.clients.remove(old_client)
                return result
            except Exception as error:
                if pool and prior_pool:
                    pool.settings, pool.client = prior_pool
                for service, old_settings, old_chat, old_stores, engines in previous:
                    service.settings, service.config, service.chat = old_settings, old_settings.config, old_chat
                    service.stores = service.libraries = old_stores
                    service.batch.settings, service.batch.chat = old_settings, old_chat
                    for key, (engine_settings, schema, entity_prompt, relation_prompt) in engines.items():
                        engine = service.ontology_engines[key]
                        engine.settings, engine.schema = engine_settings, schema
                        engine.entity_prompt, engine.relation_prompt = entity_prompt, relation_prompt
                    service.query_cache.clear()
                if saved:
                    if prior_text is None:
                        prior_file.unlink(missing_ok=True)
                    else:
                        atomic_write(prior_file, prior_text)
                logger.exception('OSBI dashboard configuration was not applied')
                raise HTTPException(422, 'Configuration could not be saved or applied') from error
            finally:
                try:
                    if client:
                        await client.close()
                finally:
                    self.applying = False
                    self.ready.set()

    async def dispatch(self, request, call_next):
        path = request.url.path
        supplied = request.query_params.get('token', '')
        if path.rstrip('/') == '/dashboard' and supplied:
            if not hmac.compare_digest(supplied.encode(), self.token.encode()):
                return JSONResponse({'detail': 'Invalid dashboard token'}, status_code=401)
            response = RedirectResponse('/dashboard/', status_code=303)
            response.set_cookie(COOKIE, self.token, httponly=True, samesite='strict',
                                secure=request.url.scheme == 'https', max_age=30*86400, path='/dashboard')
            return response
        if not self.authorized(request):
            return HTMLResponse('<!doctype html><title>OSBI server access</title><h1>OSBI server dashboard</h1><p>Open the dashboard URL with the access token generated on first startup.</p>', status_code=401)
        if request.method not in {'GET', 'HEAD'}:
            origin = request.headers.get('origin')
            if request.headers.get('x-osbi-admin') != '1' or (origin and urlsplit(origin).netloc != request.headers.get('host')):
                return JSONResponse({'detail':'Invalid dashboard request origin'}, status_code=403)
        if path.startswith('/dashboard/api/read/'):
            target = '/' + path.removeprefix('/dashboard/api/read/')
            expected = 'POST' if target.endswith(('/query', '/evidence')) else 'GET'
            if not READ_ROUTES.fullmatch(target) or request.method != expected:
                return JSONResponse({'detail':'Dashboard operation not available'}, status_code=404)
            try:
                async with self.operation():
                    service = await self.scoped_service(request.query_params.get('net'))
                    context = _active_service.set(service)
                    old_path, old_raw = request.scope['path'], request.scope.get('raw_path')
                    request.scope['path'], request.scope['raw_path'] = target, target.encode()
                    request.state.node_id = None
                    try:
                        return await call_next(request)
                    finally:
                        request.scope['path'], request.scope['raw_path'] = old_path, old_raw
                        _active_service.reset(context)
            except HTTPException as error:
                return JSONResponse({'detail':error.detail}, status_code=error.status_code, headers=error.headers)
        return await call_next(request)


def install(app):
    router = APIRouter(prefix='/dashboard', include_in_schema=False)

    def manager():
        value = getattr(app.state, 'dashboard', None)
        if value is None:
            raise HTTPException(503, 'Dashboard is unavailable for this server fixture')
        return value

    @router.get('')
    @router.get('/')
    async def index():
        return FileResponse(STATIC / 'dashboard.html', headers={'Cache-Control':'no-store'})

    @router.get('/assets/{name}')
    async def asset(name: str):
        if name not in {'dashboard.js', 'dashboard.css', 'echarts.min.js'}:
            raise HTTPException(404)
        return FileResponse(STATIC / name)

    @router.get('/api/networks')
    async def networks():
        async with manager().operation():
            return {'items':await manager().networks()}

    @router.get('/api/overview')
    async def overview(net: str | None = None):
        async with manager().operation():
            return await manager().overview(net)

    @router.get('/api/sources')
    async def sources(net: str | None = None, node: str | None = None):
        async with manager().operation():
            service = await manager().scoped_service(net)
            return {'items':await service.metrics.query(node, limit=2000)}

    @router.get('/api/configuration')
    async def configuration():
        return manager().configuration()

    @router.put('/api/configuration')
    async def configure(patch: ConfigurationPatch):
        return await manager().apply(patch)

    @router.post('/api/logout')
    async def logout():
        response = JSONResponse({'signedOut':True})
        response.delete_cookie(COOKIE, path='/dashboard')
        return response

    app.include_router(router)
