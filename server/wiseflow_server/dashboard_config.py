"""Validated dashboard configuration stored in the server's own data directory."""
from dataclasses import replace
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile
from urllib.parse import urlsplit

from .prompts import SERVER_PROMPT_KEYS, validate_prompts
from .runtime_config import _fingerprint

MODEL_FIELDS = {'baseUrl', 'apiKey', 'selected', 'ontology', 'fallback', 'concurrency', 'timeoutSeconds'}
CHANNEL_FIELDS = {'title', 'statement', 'dateWindowDays', 'rules'}


def directory(settings):
    return settings.data_dir / 'dashboard'


def read_document(settings):
    path = directory(settings) / 'config.json'
    if not path.exists():
        return {}
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise ValueError('Cannot read saved dashboard configuration') from error
    if not isinstance(value, dict):
        raise ValueError('Saved dashboard configuration must be an object')
    return value


def atomic_write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    descriptor, temporary = tempfile.mkstemp(prefix='.osbi-config-', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def validate_document(base, document):
    """Validate without writing files or opening a second graph owner."""
    from .ontology_schema import OntologySchema
    if not isinstance(document, dict) or set(document) - {'version', 'models', 'channels', 'schemas', 'prompts'}:
        raise ValueError('Unsupported dashboard configuration fields')
    if document.get('version', 1) != 1:
        raise ValueError('Unsupported dashboard configuration version')
    for key in ('models', 'channels', 'schemas', 'prompts'):
        if not isinstance(document.get(key, {}), dict):
            raise ValueError(f'{key} must be an object')
    models = document.get('models', {})
    if set(models) - MODEL_FIELDS:
        raise ValueError('Unsupported model fields')
    for key in ('baseUrl', 'selected', 'ontology', 'fallback'):
        if key in models and (not isinstance(models[key], str) or not models[key].strip()):
            raise ValueError(f'{key} must be a nonempty string')
    endpoint = urlsplit(models.get('baseUrl', base.base_url))
    if endpoint.scheme not in {'http', 'https'} or not endpoint.hostname or endpoint.username or endpoint.password or endpoint.query or endpoint.fragment:
        raise ValueError('Model endpoint must be an HTTP(S) URL without credentials, query or fragment')
    if 'apiKey' in models and not isinstance(models['apiKey'], str):
        raise ValueError('Model API key must be a string')
    concurrency = models.get('concurrency', base.concurrency)
    if type(concurrency) is not int or not 1 <= concurrency <= 64:
        raise ValueError('Model concurrency must be an integer from 1 to 64')
    timeout = models.get('timeoutSeconds', base.timeout)
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or not 0 < timeout <= 86400:
        raise ValueError('Model timeout must be finite and between 0 and 86400 seconds')
    for key, value in document.get('channels', {}).items():
        if key not in base.config.channels or not isinstance(value, dict) or set(value) - CHANNEL_FIELDS:
            raise ValueError('Channel edits must reference an existing channel and supported fields')
        for field in ('title', 'statement'):
            if field in value and (not isinstance(value[field], str) or not value[field].strip() or len(value[field]) > 50000):
                raise ValueError(f'Channel {field} must be a nonempty string of at most 50000 characters')
        days = value.get('dateWindowDays')
        if days is not None and (type(days) is not int or not 1 <= days <= 36500):
            raise ValueError('Publication window must be null or a positive number of days')
        if 'rules' in value and not isinstance(value['rules'], dict):
            raise ValueError('Channel rules must be an object')
    for key, text in document.get('schemas', {}).items():
        if key not in base.config.stores or not isinstance(text, str) or not 1 <= len(text) <= 1000000:
            raise ValueError('Schema edits must reference an existing library and nonempty Turtle text')
        try:
            OntologySchema(text)
        except Exception as error:
            raise ValueError(f'Invalid Turtle ontology schema for library {key}') from error
    for key, text in document.get('prompts', {}).items():
        if key not in SERVER_PROMPT_KEYS or (text is not None and (not isinstance(text, str) or not text.strip() or len(text) > 64000)):
            raise ValueError('Prompt overrides must use supported keys and nonempty strings, or null to reset')
    return document


def apply_document(base, document, *, write_schemas=False):
    validate_document(base, document)
    config = base.config
    values = document.get('models', {})
    models = replace(config.models,
        base_url=values.get('baseUrl', base.base_url).strip().rstrip('/'),
        selected=values.get('selected', base.selected_model).strip(),
        ontology=values.get('ontology', base.ontology_model).strip(),
        fallback=values.get('fallback', base.fallback_model).strip(),
        concurrency=values.get('concurrency', base.concurrency),
        timeout_seconds=values.get('timeoutSeconds', base.timeout),
        api_key_value=values.get('apiKey', base.api_key))
    channels = dict(config.channels)
    for key, changes in document.get('channels', {}).items():
        fields = {dict(dateWindowDays='date_window_days').get(name, name): value for name, value in changes.items()}
        channels[key] = replace(channels[key], **fields)
    stores = dict(config.stores)
    for key, text in document.get('schemas', {}).items():
        fingerprint = hashlib.sha256(text.encode()).hexdigest()
        path = directory(base) / 'schemas' / f'{key}-{fingerprint}.ttl'
        if write_schemas and (not path.exists() or path.read_text(encoding='utf-8') != text):
            atomic_write(path, text)
        stores[key] = replace(stores[key], schema_path=path, schema_fingerprint=fingerprint)
    config = replace(config, models=models, channels=channels, stores=stores,
                     config_fingerprint=_fingerprint(models, config.batch, stores, channels, config.seeds))
    prompts = dict(base.prompts)
    for key, value in document.get('prompts', {}).items():
        if value is None:
            prompts.pop(key, None)
        else:
            prompts[key] = value
    validate_prompts(prompts)
    return replace(base, config=config, base_url=models.base_url, api_key=models.api_key,
                   selected_model=models.selected, ontology_model=models.ontology,
                   fallback_model=models.fallback, concurrency=models.concurrency,
                   timeout=models.timeout_seconds, prompts=prompts, _dashboard_base=base)


def load_settings(base):
    return apply_document(base, read_document(base), write_schemas=True)
