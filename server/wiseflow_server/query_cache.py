"""Versioned, service-owned read views shared by graph and evidence queries."""
import asyncio
from collections import OrderedDict
from contextlib import asynccontextmanager
from dataclasses import dataclass

from .read_graph import GraphIndex, normalize_graph_data
from .read_model import Snapshot, build_snapshot

MAX_LIBRARIES = 8
MAX_CHANNEL_VIEWS = 8


def read_revision(service, library_id):
    """Return a cheap change token, or disable reuse for unversioned owners."""
    engine = service.engine(library_id)
    store_revision = getattr(engine.store, 'revision', '')
    queue_revision = getattr(service.queue, 'revision', '')
    schema_revision = getattr(getattr(engine, 'schema', None), 'fingerprint', '')
    if not store_revision or not queue_revision or not schema_revision:
        return None
    seeds = getattr(service.settings, 'seed_paths', None)
    return (store_revision, queue_revision, schema_revision,
            tuple(str(path) for path in seeds) if seeds is not None else None)


@dataclass(frozen=True)
class EvidenceView:
    entries: tuple
    snapshot: Snapshot


class LibraryView:
    def __init__(self, revision, entries):
        self.revision = revision
        self.entries = entries
        self.evidence = OrderedDict()
        self.graph = None


class QueryCache:
    """Keep one revision per library, with bounded channel-specific snapshots.

    Cached values are read-only. Filters, pagination and authorization remain
    request-local; neither evidence pages nor query results are cached here.
    """

    def __init__(self, service):
        self.service = service
        self.views = OrderedDict()
        self.locks = {}

    def clear(self):
        self.views.clear()

    @asynccontextmanager
    async def _lock(self, library_id):
        entry = self.locks.setdefault(library_id, [asyncio.Lock(), 0])
        entry[1] += 1
        try:
            async with entry[0]:
                yield
        finally:
            entry[1] -= 1
            if entry[1] == 0:
                self.locks.pop(library_id, None)

    async def _evidence(self, view, library_id, channel):
        if channel in view.evidence:
            view.evidence.move_to_end(channel)
            return view.evidence[channel]
        entries = (view.entries if channel is None else tuple(
            (job_id, result) for job_id, result in view.entries
            if (result.get('provenance') or {}).get('channel') == channel))
        snapshot = await asyncio.to_thread(
            build_snapshot, library_id, [result for _, result in entries],
            seed_paths=getattr(self.service.settings, 'seed_paths', None))
        evidence = EvidenceView(entries, snapshot)
        view.evidence[channel] = evidence
        # Keep the library-wide view alongside at most eight channel views.
        channels = [key for key in view.evidence if key is not None]
        for key in channels[:-MAX_CHANNEL_VIEWS]:
            del view.evidence[key]
        return evidence

    async def get(self, library_id, *, graph=False, channel=None, collect=None):
        """Share preparation across requests, publishing only stable versions."""
        async with self._lock(library_id):
            service = self.service
            revision = read_revision(service, library_id)
            view = self.views.get(library_id)
            engine = service.engine(library_id)
            if revision is None or view is None or view.revision != revision:
                # Release the obsolete revision before preparing its replacement.
                self.views.pop(library_id, None)
                receipts = await service.queue.done_receipts(library_id)

                def load():
                    entries = []
                    for job in receipts:
                        result = engine.store.read(job['receipt']['id'])
                        if result is not None:
                            entries.append((job['id'], result))
                    return tuple(entries)

                view = LibraryView(revision, await asyncio.to_thread(load))
            evidence = await self._evidence(view, library_id, None if graph else channel)
            if graph and view.graph is None:
                raw = await asyncio.to_thread(collect, engine.store.store)

                def index():
                    schema = engine.schema
                    classes = {label: uri.rsplit('#', 1)[-1].rsplit('/', 1)[-1]
                               for label, uri in schema.classes.items()}
                    predicates = {value['uri'].rsplit('#', 1)[-1].rsplit('/', 1)[-1]: label
                                  for label, value in schema.predicates.items()}
                    data = normalize_graph_data(raw, evidence.snapshot, classes)
                    data['schemaId'] = schema.fingerprint
                    data['edges'] = [dict(edge, label=predicates.get(edge['pred'], edge['pred']))
                                     for edge in data['edges']]
                    return GraphIndex(data)

                view.graph = await asyncio.to_thread(index)
            if revision is not None and revision == read_revision(service, library_id):
                self.views[library_id] = view
                self.views.move_to_end(library_id)
                while len(self.views) > MAX_LIBRARIES:
                    self.views.popitem(last=False)
            else:
                # A concurrent mutation must be re-read on the next request.
                self.views.pop(library_id, None)
            return view.graph if graph else evidence


def cache_for(service):
    """Attach the cache to the selected service, never to a shared app/router."""
    cache = getattr(service, 'query_cache', None)
    if cache is None:
        cache = service.query_cache = QueryCache(service)
    return cache
