"""Apply the normalized read model to viewer-shaped graph/query data.

The viewer collector reads Oxigraph directly (raw merged nodes/edges). This
mapping layer redirects alias URIs onto their normalized representative,
overrides names/labels/degrees with the read-model values, removes dropped
generic hubs and adds the seed skeleton — the same view the evidence API
serves. Read-only: the store is never modified.
"""
from __future__ import annotations

from collections import defaultdict

from fastapi import HTTPException

from .read_model import SEED_CLASS_LABELS, uri_map

_SEED_CLASS_BY_LABEL = {label: short for short, label in SEED_CLASS_LABELS.items()}


class GraphIndex:
    """Read-only URI, alias, name, class and adjacency indexes for one view."""

    def __init__(self, data):
        self.data = data
        self.nodes = {node['id']: node for node in data['nodes']}
        self.aliases, self.names = defaultdict(list), defaultdict(list)
        self.adjacency, self.classes = defaultdict(list), defaultdict(list)
        self.ranked = sorted(data['nodes'], key=lambda n: (-n.get('nblocks', 0), n['name'], n['id']))
        self.display_nodes = sorted(data['nodes'], key=lambda n: (-n.get('nblocks', 0), n['id']))
        for node in data['nodes']:
            self.names[node['name']].append(node)
            for alias in set(node.get('aliases') or []):
                self.aliases[alias].append(node)
        for node in self.ranked:
            for label in {node.get('cls', ''), *(node.get('up') or [])}:
                self.classes[label].append(node)
        for edge in data['edges']:
            self.adjacency[edge['source']].append((edge['target'], edge))
            self.adjacency[edge['target']].append((edge['source'], edge))

    def resolve(self, value):
        if value in self.nodes:
            return value
        legacy = self.aliases.get(value, ())
        if len(legacy) == 1:
            return legacy[0]['id']
        matches = self.names.get(value) or [node for node in self.nodes.values() if value in node['name']]
        if len(matches) != 1:
            raise HTTPException(409 if matches else 404, detail={
                'message': 'Choose an entity URI' if matches else 'Entity not found', 'candidates': matches})
        return matches[0]['id']

    def entities(self, text='', label=None):
        rows = self.classes.get(label, ()) if label else self.ranked
        return [node for node in rows if text in node['name']]


def normalize_graph_data(data: dict, snapshot, class_by_label: dict | None = None) -> dict:
    """Return a copy of viewer data with read-model normalization applied.

    ``class_by_label`` maps Chinese class labels to schema short names so a
    relabelled node also carries the matching ``cls`` for the viewer.
    """
    class_by_label = class_by_label or {}
    mapping = uri_map(snapshot)
    nodes: dict[str, dict] = {}

    def normalized_fields(node: dict, snap: dict) -> None:
        node['name'] = snap.get('name') or node.get('name', '')
        node['label'] = snap.get('label') or node.get('label', '')
        node['canonicalName'] = snap.get('canonicalName') or node['name']
        node['degree'] = snap.get('degree', 0)
        node['regionLevel'] = snap.get('regionLevel')
        node['seed'] = bool(snap.get('seed'))
        if snap.get('qualified') is not None:
            node['qualified'] = snap['qualified']
        cls = (class_by_label.get(node['label'])
               or _SEED_CLASS_BY_LABEL.get(node['label']))
        if cls:
            node['cls'] = cls

    for raw in data.get('nodes', []):
        uri = mapping.get(raw['id'], raw['id'])
        snap = snapshot.nodes.get(uri)
        if snap is None:
            # Dropped generic hub (or a node outside the active block set).
            continue
        existing = nodes.get(uri)
        if existing is not None:
            for source in raw.get('sources', []):
                if source not in existing['sources']:
                    existing['sources'].append(source)
            for alt in raw.get('alt_cls', []):
                if alt != existing['cls'] and alt not in existing.setdefault('alt_cls', []):
                    existing['alt_cls'].append(alt)
            continue
        node = dict(raw)
        node['id'] = uri
        node['nblocks'] = len(snap.get('blockIds') or [])
        normalized_fields(node, snap)
        nodes[uri] = node

    # Seed skeleton nodes missing from the raw collection (seeds live in a
    # standalone graph and carry no extraction blocks).
    for uri, snap in snapshot.nodes.items():
        if not snap.get('seed') or uri in nodes:
            continue
        node = dict(id=uri, name=snap['name'],
                    cls=_SEED_CLASS_BY_LABEL.get(snap.get('label'), ''),
                    nblocks=0, up=[], sources=[], out_edges=0, in_edges=0)
        normalized_fields(node, snap)
        nodes[uri] = node

    edges, seen = [], set()
    for raw in data.get('edges', []):
        source = mapping.get(raw['source'], raw['source'])
        target = mapping.get(raw['target'], raw['target'])
        if source not in nodes or target not in nodes:
            continue
        key = (source, raw['pred'], target)
        if key in seen:
            continue
        seen.add(key)
        edges.append(dict(source=source, target=target, pred=raw['pred']))
    for edge in snapshot.edges.values():
        if not edge.get('seed'):
            continue
        source, target = edge['subject'], edge['object']
        if source not in nodes or target not in nodes:
            continue
        pred = str(edge['predicate']).rsplit('#', 1)[-1].rsplit('/', 1)[-1]
        key = (source, pred, target)
        if key in seen:
            continue
        seen.add(key)
        edges.append(dict(source=source, target=target, pred=pred))

    for node in nodes.values():
        node['out_edges'] = 0
        node['in_edges'] = 0
    for edge in edges:
        nodes[edge['source']]['out_edges'] += 1
        nodes[edge['target']]['in_edges'] += 1

    result = dict(data)
    result['nodes'] = list(nodes.values())
    result['edges'] = edges
    result['normalization'] = snapshot.normalization
    return result
