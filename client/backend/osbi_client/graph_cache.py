"""Bounded dashboard snapshots, isolated by server and credentials."""
from contextlib import asynccontextmanager
import asyncio
import json
import time

from osbi_contracts.storage import digest, encode

MAX_AGE_SECONDS = 7 * 86400
MAX_ENTRIES = 24
MAX_BYTES = 64 * 1024 * 1024
CATALOGUE_FRESH_SECONDS = 30


class GraphCache:
    def __init__(self, state):
        self.state = state
        self.locks = {}
        state.script("""
        CREATE TABLE IF NOT EXISTS graph_catalogue (
          scope TEXT PRIMARY KEY,body TEXT NOT NULL,updated REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS graph_snapshots (
          scope TEXT NOT NULL,library TEXT NOT NULL,body TEXT NOT NULL,
          updated REAL NOT NULL,size INTEGER NOT NULL,PRIMARY KEY(scope,library));
        """)

    @staticmethod
    def scope(config):
        # Persist only the digest; never put a server key in cache metadata.
        return digest(['dashboard-graph/v1', config.serverUrl, config.serverKey, config.serverCA])

    def catalogue(self, config, *, fresh=False):
        row = self.state.one('SELECT * FROM graph_catalogue WHERE scope=?', (self.scope(config),))
        age = CATALOGUE_FRESH_SECONDS if fresh else MAX_AGE_SECONDS
        return json.loads(row['body']) if row and row['updated'] > time.time() - age else None

    def save_catalogue(self, config, items):
        scope, now = self.scope(config), time.time()
        libraries = {item.get('schemaRef') or item.get('schema_ref') or item['id'] for item in items}
        with self.state.transaction() as conn:
            conn.execute('INSERT OR REPLACE INTO graph_catalogue VALUES (?,?,?)', (scope, encode(items), now))
            for row in conn.execute('SELECT library FROM graph_snapshots WHERE scope=?', (scope,)).fetchall():
                if row['library'] not in libraries:
                    conn.execute('DELETE FROM graph_snapshots WHERE scope=? AND library=?', (scope, row['library']))
            conn.execute('DELETE FROM graph_catalogue WHERE updated<=?', (now - MAX_AGE_SECONDS,))
            conn.execute('DELETE FROM graph_catalogue WHERE scope NOT IN '
                         '(SELECT scope FROM graph_catalogue ORDER BY updated DESC LIMIT ?)', (MAX_ENTRIES,))

    def get(self, config, library):
        row = self.state.one('SELECT * FROM graph_snapshots WHERE scope=? AND library=?',
                             (self.scope(config), library))
        return json.loads(row['body']) if row and row['updated'] > time.time() - MAX_AGE_SECONDS else None

    def put(self, config, library, graph):
        body, now = encode(graph), time.time()
        size = len(body.encode())
        if size > MAX_BYTES:
            self.state.execute('DELETE FROM graph_snapshots WHERE scope=? AND library=?',
                               (self.scope(config), library))
            return
        with self.state.transaction() as conn:
            conn.execute('INSERT OR REPLACE INTO graph_snapshots VALUES (?,?,?,?,?)',
                         (self.scope(config), library, body, now, size))
            conn.execute('DELETE FROM graph_snapshots WHERE updated<=?', (now - MAX_AGE_SECONDS,))
            total = 0
            for index, row in enumerate(conn.execute(
                    'SELECT scope,library,size FROM graph_snapshots ORDER BY updated DESC').fetchall()):
                total += row['size']
                if index >= MAX_ENTRIES or total > MAX_BYTES:
                    conn.execute('DELETE FROM graph_snapshots WHERE scope=? AND library=?',
                                 (row['scope'], row['library']))

    @asynccontextmanager
    async def loading(self, config, library):
        key = (self.scope(config), library)
        entry = self.locks.setdefault(key, [asyncio.Lock(), 0])
        entry[1] += 1
        try:
            async with entry[0]:
                yield
        finally:
            entry[1] -= 1
            if entry[1] == 0:
                self.locks.pop(key, None)
