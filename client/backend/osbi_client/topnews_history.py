"""Durable TopNews coverage signatures, private to one client database."""
from __future__ import annotations

import logging
from pathlib import Path
import re

from osbi_contracts.storage import digest
from osbi_contracts.urls import canonical_url, normalize_publish_date

from .shadow_candidates import _event_names, _is_national_event
from .shadow_snapshot import _normalize_title

logger = logging.getLogger(__name__)
_OUTPUT_DATE = re.compile(r'topnews_graph_(\d{4}-\d{2}-\d{2})\.txt$')
_WECHAT_PREFIX = re.compile(r'^//.*?\s+(\d{4}-\d{2}-\d{2})\s*//\s*')


def coverage_keys(item: dict) -> set[str]:
    """Match article identities permanently and titles/events on their source day.

    Publication dates may be corrected without changing the source URL. Title
    and event signatures retain the date so recurring activities stay eligible.
    Merged duplicate URLs belong to the same covered story.
    """
    keys = set()
    if item.get('articleId'):
        keys.add(digest(['article', item['articleId']]))
    for value in [item.get('url', ''), *(item.get('duplicateUrls') or [])]:
        url = canonical_url(value)
        if url:
            keys.add(digest(['url', url]))
    published = normalize_publish_date(item.get('publishedDate') or '')
    if published:
        title = _normalize_title(item.get('title', ''))
        if title:
            keys.add(digest(['title', published, title]))
        for name in _event_names(item):
            if not _is_national_event(name):
                keys.add(digest(['event', published, name]))
    return keys


class TopNewsHistory:
    """Use one history across boards/profiles, with no shared-server writes."""

    def __init__(self, state):
        self.state = state
        self._known: dict[str, bool] = {}

    def contains(self, item: dict) -> bool:
        keys = coverage_keys(item)
        missing = sorted(keys - self._known.keys())
        # Bound SQLite parameters even for a story with many merged sources.
        for offset in range(0, len(missing), 400):
            batch = missing[offset:offset + 400]
            rows = self.state.rows(
                'SELECT key FROM topnews_history WHERE key IN (%s)'
                % ','.join('?' for _ in batch), batch)
            found = {row['key'] for row in rows}
            self._known.update({key: key in found for key in batch})
        return any(self._known[key] for key in keys)

    def mark(self, items: list[dict], reported_date: str) -> int:
        keys = {key for item in items for key in coverage_keys(item)}
        with self.state.transaction() as conn:
            conn.executemany(
                'INSERT OR IGNORE INTO topnews_history(key,reported_date) VALUES (?,?)',
                [(key, reported_date) for key in sorted(keys)])
        self._known.update({key: True for key in keys})
        return len(items)

    def seed_from_outputs(self, directory: Path) -> int:
        """Import retained daily files before they can be overwritten by a new run.

        Unchanged files are skipped; unreadable files remain retryable. Old
        non-WeChat output lacks source dates, so its URLs provide the history.
        """
        imported = 0
        for path in sorted(Path(directory).glob('topnews_graph_*.txt')):
            match = _OUTPUT_DATE.fullmatch(path.name)
            if not match:
                continue
            try:
                stat = path.stat()
                prior = self.state.one(
                    'SELECT modified_ns,size FROM topnews_history_imports WHERE name=?',
                    (path.name,))
                if prior and (prior['modified_ns'], prior['size']) == (stat.st_mtime_ns, stat.st_size):
                    continue
                text = path.read_text(encoding='utf-8')
            except (OSError, UnicodeError):
                logger.warning('Cannot import TopNews history: %s', path.name)
                continue
            items = []
            in_news = False
            previous = ''
            for line in text.splitlines():
                line = line.strip()
                if line.startswith('#'):
                    heading = line.lstrip('#').strip().casefold()
                    in_news = heading not in {'加油站', 'do you know', 'did you know'}
                    previous = ''
                    continue
                if in_news and re.fullmatch(r'https?://\S+', line):
                    prefix = _WECHAT_PREFIX.match(previous)
                    items.append(dict(url=line,
                                      title=_WECHAT_PREFIX.sub('', previous),
                                      publishedDate=prefix.group(1) if prefix else ''))
                previous = line
            self.mark(items, reported_date=match.group(1))
            self.state.execute(
                'INSERT OR REPLACE INTO topnews_history_imports(name,modified_ns,size) VALUES (?,?,?)',
                (path.name, stat.st_mtime_ns, stat.st_size))
            imported += len(items)
        return imported
