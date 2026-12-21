"""Article-level report rules and evidence-scoped snapshot views."""
from copy import deepcopy
import re
import unicodedata

from .shadow_snapshot import ShadowSnapshot, SnapshotService

WEEKLY_TOPIC_MAX_ATTEMPTS = 3


def matching_terms(text, terms):
    """Match normalized text, with Latin boundaries that still allow AI社工."""
    text = unicodedata.normalize('NFKC', str(text or '')).casefold()
    hits, seen = [], set()
    for original in terms:
        term = unicodedata.normalize('NFKC', str(original)).strip().casefold()
        if not term or term in seen:
            continue
        seen.add(term)
        left = r'(?<![a-z0-9_])' if re.match(r'[a-z0-9_]', term) else ''
        right = r'(?![a-z0-9_])' if re.search(r'[a-z0-9_]$', term) else ''
        if re.search(left + re.escape(term) + right, text):
            hits.append(original)
    return hits


def article_text(snapshot, article):
    """Use all returned evidence blocks, never only the first excerpt."""
    return '\n'.join(snapshot.blocks[bid].get('rawText', '')
                     for bid in article.get('blockIds', []) if bid in snapshot.blocks)


def article_excerpt(body, title, terms, limit=1800):
    """Prefer source passages covering terms absent from the article title."""
    if not terms:
        return body[:limit]
    candidates = []
    for index, paragraph in enumerate(body.splitlines()):
        hits = matching_terms(paragraph, terms)
        if not hits:
            continue
        normalized = unicodedata.normalize('NFKC', paragraph).casefold()
        starts = {max(0, normalized.find(unicodedata.normalize('NFKC', hit).casefold()) - 120)
                  for hit in hits}
        for start in starts:
            text = paragraph[start:start + 600]
            candidates.append((index, start, text, set(matching_terms(text, terms))))
    selected, covered = [], set(matching_terms(title, terms))
    while candidates and len(selected) < 3:
        best = min(candidates, key=lambda part: (-len(part[3] - covered), part[0], part[1]))
        candidates.remove(best)
        selected.append(best)
        covered.update(best[3])
        candidates = [part for part in candidates
                      if part[0] != best[0] or abs(part[1] - best[1]) >= 400]
    return '\n…\n'.join(part[2] for part in sorted(selected))[:limit] if selected else body[:limit]


def local_article_ids(snapshot, rules):
    result = set()
    for aid, article in snapshot.articles.items():
        text = article.get('title', '') + '\n' + article_text(snapshot, article)
        if rules.keywords and not matching_terms(text, rules.keywords):
            continue
        if matching_terms(text, rules.excludeKeywords):
            continue
        result.add(aid)
    return result


def subset_snapshot(snapshot, article_ids):
    """Keep selected evidence and seed structure without mutating the source."""
    ids = set(article_ids) & snapshot.articles.keys()
    articles = {aid: deepcopy(snapshot.articles[aid]) for aid in sorted(ids)}
    block_ids = {bid for article in articles.values() for bid in article['blockIds']}
    blocks = {bid: deepcopy(block) for bid, block in snapshot.blocks.items() if bid in block_ids}
    edges = {}
    for key, original in snapshot.edges.items():
        source_ids = set(original.get('articleIds', []))
        if source_ids and not source_ids & ids:
            continue
        if not source_ids and not original.get('seed'):
            continue
        edge = deepcopy(original)
        edge['articleIds'] = sorted(source_ids & ids)
        edge['blockIds'] = [bid for bid in edge.get('blockIds', []) if bid in block_ids]
        edges[key] = edge
    node_ids = {uri for article in articles.values() for uri in article['nodeUris']}
    node_ids.update(uri for edge in edges.values() for uri in (edge['subject'], edge['object']))
    nodes = {}
    for uri in node_ids:
        if uri not in snapshot.nodes:
            continue
        node = deepcopy(snapshot.nodes[uri])
        node['articleIds'] = [aid for aid in node.get('articleIds', []) if aid in ids]
        node['blockIds'] = [bid for bid in node.get('blockIds', []) if bid in block_ids]
        nodes[uri] = node
    return ShadowSnapshot(snapshot.library_id, blocks, articles, nodes, edges,
                          normalization=deepcopy(snapshot.normalization),
                          warnings=list(snapshot.warnings))


def selected_services(services, focus, boards=None):
    """Scope aggregate writing to evidence actually selected for each board."""
    allowed = set(focus) if boards is None else set(boards)
    result = {}
    for board, service in services.items():
        ids = {item['articleId'] for item in focus.get(board, {}).get('items', [])}
        result[board] = SnapshotService(subset_snapshot(
            service.snapshot, ids if board in allowed else set()))
    return result
