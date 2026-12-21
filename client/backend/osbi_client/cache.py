"""Persistent bounded acquisition caches, separate from server processing identity."""
import json
from pathlib import Path
import time
from osbi_contracts.storage import digest, encode
from osbi_contracts.urls import canonical_url

IMAGE_TEXT_TTL_SECONDS = 7 * 86400
IMAGE_TEXT_MAX_ENTRIES = 5000


class LocalCache:
    def __init__(self, state):
        self.state = state
        state.script("""
        CREATE TABLE IF NOT EXISTS capture_cache (
          id TEXT PRIMARY KEY,body TEXT NOT NULL,captured REAL NOT NULL,expires REAL NOT NULL,size INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS capture_aliases (
          id TEXT PRIMARY KEY,entry_id TEXT NOT NULL REFERENCES capture_cache(id) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS capture_failures (
          id TEXT PRIMARY KEY,body TEXT NOT NULL,captured REAL NOT NULL,expires REAL NOT NULL,size INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS submission_cache (
          id TEXT PRIMARY KEY,owner_id TEXT NOT NULL,body TEXT NOT NULL DEFAULT '{}',
          expires REAL NOT NULL,updated REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS image_text_cache (
          id TEXT PRIMARY KEY,body TEXT NOT NULL,expires REAL NOT NULL,updated REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS capture_age ON capture_cache(captured);
        CREATE INDEX IF NOT EXISTS capture_failure_age ON capture_failures(captured);
        CREATE INDEX IF NOT EXISTS submission_age ON submission_cache(updated);
        CREATE INDEX IF NOT EXISTS image_text_age ON image_text_cache(updated);
        """)

    @staticmethod
    def scope(source, config, first_page):
        identity = ['capture-material/v1', source.profile, source.kind, config.headless,
                    [s.model_dump() for s in source.steps] if first_page else []]
        if config.vision.enabled:
            from .vision import vision_identity
            identity.append(vision_identity(config.vision))
        return digest(identity)

    def capture_get(self, url, scope, policy, *, now=None):
        now = time.time() if now is None else now
        ttl = policy.ttl(url)
        if not ttl:
            return None
        row = self.state.one("SELECT c.* FROM capture_cache c JOIN capture_aliases a ON a.entry_id=c.id WHERE a.id=?",
                             (digest([scope, canonical_url(url)]),))
        if not row or min(row['expires'], row['captured'] + ttl) <= now:
            return None
        body = json.loads(row['body'])
        meta = body.get('meta', {})
        for target in (meta.get('finalUrl', ''), meta.get('canonicalUrl', '')):
            if canonical_url(target) and row['captured'] + policy.ttl(target) <= now:
                return None
        if 'meta' in body:
            body['meta']['requestedUrl'] = url
        return body

    def capture_put(self, url, scope, body, policy, *, now=None):
        now = time.time() if now is None else now
        ttl = policy.ttl(url)
        encoded = encode(body)
        size = len(encoded.encode())
        complete = bool(body.get('feedUrls') or body.get('blocks') or body.get('links'))
        if body.get('status') and body['status'] != {'access': 'ok', 'load': 'ready'}:
            complete = False
        meta = body.get('meta', {})
        aliases = {canonical_url(u) for u in (url, meta.get('finalUrl', ''), meta.get('canonicalUrl', ''))}
        aliases.discard('')
        if complete:
            # A successful retry supersedes failures even if its material is not cached.
            for alias in aliases:
                self.state.execute("DELETE FROM capture_failures WHERE id=?", (self.failure_key(alias, scope),))
        if not complete or not ttl or size > policy.maxBytes or body.get('meta', {}).get('mediaPending'):
            return
        key = digest([scope, canonical_url(url)])
        ttl = min([ttl, *[policy.ttl(alias) for alias in aliases]])
        if not ttl:
            return
        with self.state.transaction() as conn:
            conn.execute("""INSERT INTO capture_cache VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                body=excluded.body,captured=excluded.captured,expires=excluded.expires,size=excluded.size""",
                (key, encoded, now, now + ttl, size))
            conn.execute("DELETE FROM capture_aliases WHERE entry_id=?", (key,))
            for alias in aliases:
                conn.execute("INSERT OR REPLACE INTO capture_aliases VALUES (?,?)", (digest([scope, alias]), key))
        self.prune_capture(policy, now=now)

    @staticmethod
    def capture_revision():
        root = Path(__file__).parent
        # Repaired extractors must retry old failures, including during a hot update.
        return digest([(root / name).read_text() for name in
                       ('browser.py', 'snapshot_index.py', 'static/dom-material.js')])

    def failure_key(self, url, scope, revision=None):
        return digest(['capture-failure/v1', revision or self.capture_revision(), scope, canonical_url(url)])

    def capture_failure_get(self, url, scope, policy, *, now=None, revision=None):
        now = time.time() if now is None else now
        ttl = policy.ttl(url)
        if not ttl:
            return None
        row = self.state.one("SELECT * FROM capture_failures WHERE id=?", (self.failure_key(url, scope, revision),))
        if not row or min(row['expires'], row['captured'] + ttl) <= now:
            return None
        return json.loads(row['body'])

    def capture_failure_put(self, url, scope, code, message, policy, *, now=None, revision=None):
        # Loading, network and verification failures remain independently retryable.
        if code != 'CAPTURE_UNSUPPORTED':
            return
        now = time.time() if now is None else now
        ttl = policy.ttl(url)
        body = encode({'code': code, 'message': message})
        size = len(body.encode())
        if not ttl or size > policy.maxBytes:
            return
        self.state.execute("""INSERT INTO capture_failures VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
            body=excluded.body,captured=excluded.captured,expires=excluded.expires,size=excluded.size""",
            (self.failure_key(url, scope, revision), body, now, now + ttl, size))
        self.prune_capture(policy, now=now)

    def prune_capture(self, policy, *, now=None):
        now = time.time() if now is None else now
        with self.state.transaction() as conn:
            conn.execute("DELETE FROM capture_cache WHERE expires<=?", (now,))
            conn.execute("DELETE FROM capture_failures WHERE expires<=?", (now,))
            rows = conn.execute("""SELECT id,size,captured,'capture_cache' AS cache FROM capture_cache
                UNION ALL SELECT id,size,captured,'capture_failures' AS cache FROM capture_failures
                ORDER BY captured DESC""").fetchall()
            size = 0
            for i, row in enumerate(rows):
                size += row['size']
                if i >= policy.maxEntries or size > policy.maxBytes:
                    conn.execute(f"DELETE FROM {row['cache']} WHERE id=?", (row['id'],))

    def reserve(self, key, owner_id, ttl, *, now=None):
        if not key:
            return False
        now = time.time() if now is None else now
        with self.state.transaction() as conn:
            row = conn.execute("SELECT * FROM submission_cache WHERE id=?", (key,)).fetchone()
            if row:
                owner = conn.execute("SELECT state FROM outbox WHERE id=?", (row['owner_id'],)).fetchone()
                active = owner and owner['state'] not in {'done', 'failed', 'cancelled'}
                # Failed submissions delete their cache entry, so a surviving
                # entry with a failed/cancelled owner is always reclaimable.
                failed = (not owner and not json.loads(row['body']).get('result')) or (owner and owner['state'] in {'failed', 'cancelled'})
                if not failed and (active or row['expires'] > now):
                    return row['owner_id'] != owner_id
            conn.execute("INSERT OR REPLACE INTO submission_cache VALUES (?,?,'{}',?,?)", (key, owner_id, now + ttl, now))
        return False

    def save_result(self, key, result, remote_ids, *, failed=False):
        """Store a synchronous extract response; candidate IDs are already canonical."""
        if not key:
            return
        if failed:
            self.state.execute("DELETE FROM submission_cache WHERE id=?", (key,))
            return
        body = {'result': result, 'remoteIds': remote_ids}
        self.state.execute("UPDATE submission_cache SET body=?,updated=? WHERE id=?", (encode(body), time.time(), key))

    def submission(self, key):
        row = self.state.one("SELECT * FROM submission_cache WHERE id=?", (key,))
        return json.loads(row['body']) if row else {}

    def image_text_get(self, url, *, now=None, scope=""):
        now = time.time() if now is None else now
        row = self.state.one("SELECT * FROM image_text_cache WHERE id=?", (digest(["image-text/v2", scope, url]),))
        if not row or row['expires'] <= now:
            return None
        return row['body']

    def image_text_put(self, url, text, ttl=IMAGE_TEXT_TTL_SECONDS, *, now=None, scope=""):
        now = time.time() if now is None else now
        self.state.execute("""INSERT INTO image_text_cache VALUES (?,?,?,?) ON CONFLICT(id) DO UPDATE SET
            body=excluded.body,expires=excluded.expires,updated=excluded.updated""",
            (digest(["image-text/v2", scope, url]), text, now + ttl, now))

    def prune_image_text(self, *, now=None):
        now = time.time() if now is None else now
        with self.state.transaction() as conn:
            conn.execute("DELETE FROM image_text_cache WHERE expires<=?", (now,))
            rows = conn.execute("SELECT id FROM image_text_cache ORDER BY updated DESC").fetchall()
            for i, row in enumerate(rows):
                if i >= IMAGE_TEXT_MAX_ENTRIES:
                    conn.execute("DELETE FROM image_text_cache WHERE id=?", (row['id'],))

    def prune(self, config, *, now=None):
        now = time.time() if now is None else now
        self.prune_capture(config.captureCache, now=now)
        self.prune_image_text(now=now)
        with self.state.transaction() as conn:
            rows = conn.execute("""SELECT c.*,o.state AS owner_state FROM submission_cache c
                LEFT JOIN outbox o ON o.id=c.owner_id ORDER BY c.updated DESC""").fetchall()
            for i, row in enumerate(rows):
                if row['owner_state'] and row['owner_state'] not in {'done', 'failed', 'cancelled'}:
                    continue
                if row['expires'] <= now or i >= config.submissionCache.maxEntries:
                    conn.execute("DELETE FROM submission_cache WHERE id=?", (row['id'],))
            cutoff = now - config.submissionCache.historyDays * 86400
            old = [r[0] for r in conn.execute("SELECT id FROM runs WHERE state IN ('succeeded','failed','cancelled') AND updated<? LIMIT 200", (cutoff,))]
            for run in old:
                conn.execute("DELETE FROM outbox WHERE run_id=? AND state IN ('done','failed','cancelled')", (run,))
                if not conn.execute("SELECT 1 FROM outbox WHERE run_id=?", (run,)).fetchone():
                    conn.execute("DELETE FROM acquisition_pages WHERE run_id=?", (run,))
                    conn.execute("DELETE FROM runs WHERE id=?", (run,))
