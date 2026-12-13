"""Translate the local dashboard/MCP paths onto the OSBI server API.

Global channels come from /v1/channels; graph/query/entity endpoints are
schema-store scoped, so the proxy resolves a channel's schemaRef. Evidence is
channel-scoped (/v1/channels/{channel}/evidence). Viewer-shaped graph data is
adapted to the local dashboard envelope.
"""
import asyncio
from contextlib import nullcontext
from datetime import datetime
import re
from urllib.parse import parse_qs, urlencode

from .server_client import ServerError, request as server_request

CHANNEL_PATH = re.compile(r"channels/([a-z][a-z0-9_-]{0,63})/(graph|entities|query|evidence)")


async def _channels(config, transport, cache=None):
    result = await server_request(config, "GET", "/v1/channels", transport=transport)
    items = result.get("items") or []
    if cache is not None:
        cache.save_catalogue(config, items)
    return items


async def _schema_for(config, channel, transport, cache=None):
    items = cache.catalogue(config, fresh=True) if cache is not None else None
    if items is None:
        items = await _channels(config, transport, cache)
    for item in items:
        if item.get("id") == channel:
            return item.get("schemaRef") or item.get("schema_ref") or channel
    raise ValueError(f"未知频道：{channel}")


async def _optional(config, path, transport):
    """Decoration-only calls (labels, batch status) must not break primary data."""
    try:
        return await server_request(config, "GET", path, transport=transport)
    except ServerError:
        return {}


def _labels(stats):
    classes = {c["name"]: c["label"] for c in stats.get("classes", [])}
    predicates = {p["name"]: p["label"] for p in stats.get("predicates", [])}
    return classes, predicates


def label_graph(result, stats):
    """Give viewer nodes/edges Chinese labels and empty block lists for the UI."""
    classes, predicates = _labels(stats)
    nodes = [{**n, "label": n.get("label") or classes.get(n.get("cls", ""), n.get("cls", "")),
              "blocks": n.get("blocks", [])} for n in result.get("nodes", [])]
    edges = [{**e, "label": e.get("label") or predicates.get(e.get("pred", ""), e.get("pred", ""))}
             for e in result.get("edges", [])]
    return {**result, "nodes": nodes, "edges": edges,
            "schemaId": stats.get("schemaId") or result.get("schemaId", "")}


def graph_envelope(graph, stats, batch):
    """Map wiseflow graph + stats + batch status to the local dashboard shape."""
    result = label_graph(graph, stats)
    queue = batch.get("queue", {})
    schedule = batch.get("schedule", {})
    watermark = (batch.get("lastBatch") or {}).get("finishedAt") or 0
    if isinstance(watermark, str):
        try:
            watermark = datetime.fromisoformat(watermark).timestamp()
        except ValueError:
            watermark = 0
    result["blocks"] = {}
    result["status"] = {
        "states": {"succeeded": queue.get("done", 0), "pending": queue.get("pending", 0),
                   "retry": queue.get("retrying", 0)},
        "processingMode": "batch",
        "completedWatermark": watermark,
        "graphAllowed": True,
        "batchWindow": schedule.get("time", ""),
        "timezone": schedule.get("timezone", ""),
    }
    return result


async def fetch(daemon, method, path, payload=None, query_string=""):
    config = daemon.state.config()
    transport = daemon.transport
    cache = getattr(daemon, 'graph_cache', None)
    cache_only = parse_qs(query_string).get('cacheOnly') == ['1']
    if path == "channels":
        if cache_only:
            return {"items": (cache.catalogue(config) or []) if cache is not None else []}
        return {"items": await _channels(config, transport, cache)}
    if path == "status":
        return await server_request(config, "GET", "/health", transport=transport)
    match = CHANNEL_PATH.fullmatch(path)
    if not match:
        raise ValueError("不支持的服务接口")
    channel, action = match.groups()
    if action == 'graph' and cache_only:
        # This path is deliberately local, so saved graphs can paint offline.
        items = (cache.catalogue(config) or []) if cache is not None else []
        item = next((item for item in items if item.get('id') == channel), None)
        store = (item.get('schemaRef') or item.get('schema_ref') or channel) if item else None
        graph = cache.get(config, store) if store is not None else None
        return {**graph, 'cache': {'saved': True}} if graph is not None else None
    if action == "evidence":
        return await server_request(config, "POST", f"/v1/channels/{channel}/evidence",
                                    payload, transport=transport)
    store = await _schema_for(config, channel, transport, cache)
    if action == "query":
        body = {"source": (payload or {}).get("source", ""), "target": (payload or {}).get("target"),
                "maxHops": (payload or {}).get("depth", 1), "libraryId": store}
        result = await server_request(config, "POST", "/v1/ontology/query", body, transport=transport)
        stats = {} if result.get('schemaId') else await _optional(
            config, f"/v1/ontology/stats?libraryId={store}", transport)
        return label_graph(result, stats)
    if action == "entities":
        suffix = f"?{query_string}&libraryId={store}" if query_string else f"?libraryId={store}"
        return await server_request(config, "GET", "/v1/ontology/entities" + suffix, transport=transport)
    async with cache.loading(config, store) if cache is not None else nullcontext():
        saved = cache.get(config, store) if cache is not None else None
        query = {'libraryId': store}
        if saved and saved.get('revision'):
            query['knownRevision'] = saved['revision']
        graph, batch = await asyncio.gather(
            server_request(config, "GET", '/v1/ontology/graph?' + urlencode(query), transport=transport),
            _optional(config, f"/v1/ontology/batches/status?libraryId={store}", transport),
        )
        unchanged = bool(saved and saved.get('revision') and graph.get('notModified')
                         and graph.get('revision') == saved['revision'])
        if graph.get('notModified') and not unchanged:
            raise ValueError('共享服务图谱版本响应无效，请重试')
        if unchanged:
            graph = saved
        # Older servers need a separate stats read to supply schema labels.
        stats = {} if graph.get("schemaId") else await _optional(
            config, f"/v1/ontology/stats?libraryId={store}", transport)
        result = graph_envelope(graph, stats, batch)
        if cache is not None:
            cache.put(config, store, result)
        return {**result, 'cache': {'saved': False, 'unchanged': unchanged}}
