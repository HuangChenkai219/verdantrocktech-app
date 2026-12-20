"""Single-workspace, in-memory directory of already approved enterprise search terms.

A foreground read validates one bounded batch. For large sets the rest is indexed in
key order away from the UI. The index is never the source of a returned profile:
the caller rereads the requested IDs with the normal evidence and role checks.
"""
from __future__ import annotations

import sqlite3
from threading import Event, Lock, Thread
from time import monotonic
from ..api.auth import ApiError
from .target_markets import matches_industry

BATCH = 100
MAX_AGE = 900


def search_terms(view):
    parts = {}
    for item in view['profile_fields']:
        parts.setdefault(item['field'], item['value'].strip())
    return (view['id'], view['enterprise_id'], view['state'], view['follow_up_stage'],
            view['follow_up_priority'], parts['company_type'],
            '\n'.join((view['name'].strip(), parts['address'])).casefold(),
            '\n'.join((parts['company_type'], parts['business_contact'])).casefold())


class SearchIndex:
    """Caller holds the directory lock. FTS5 is optional on some Windows SQLite builds."""

    def __init__(self):
        db = self.db = sqlite3.connect(':memory:', check_same_thread=False)
        db.execute('PRAGMA temp_store=MEMORY')
        db.create_function('industry_matches', 2, matches_industry, deterministic=True)
        db.executescript("""
            CREATE TABLE entries (
                ordinal INTEGER PRIMARY KEY, id TEXT UNIQUE, enterprise TEXT UNIQUE,
                state TEXT, stage TEXT, priority TEXT, industry TEXT, names TEXT, extra TEXT
            );
            CREATE INDEX by_stage ON entries(stage);
            CREATE INDEX by_priority ON entries(priority);
            CREATE INDEX by_state ON entries(state);
            CREATE INDEX by_industry ON entries(industry);
        """)
        self.fts = True
        try:
            db.execute("""CREATE VIRTUAL TABLE terms USING fts5(names,extra,content='entries',
                          content_rowid='ordinal',tokenize='trigram',detail=full)""")
        except sqlite3.OperationalError as error:
            if 'no such module' not in str(error) and 'tokenizer' not in str(error):
                raise
            self.fts = False
        self.size = self.converted = 0
        self.complete = False
        self.until = monotonic() + MAX_AGE

    def append(self, batch, complete):
        values = [search_terms(v) for v in batch if v['state'] in ('prospect', 'converted')]
        with self.db as db:
            db.executemany('INSERT INTO entries VALUES(NULL,?,?,?,?,?,?,?,?)', values)
            if self.fts:
                db.execute('INSERT INTO terms(rowid,names,extra) SELECT ordinal,names,extra '
                           'FROM entries WHERE ordinal>?', (self.size,))
        self.size += len(values)
        self.converted += sum(row[2]=='converted' for row in values)
        self.complete = complete

    def select(self, *, text='', stage=None, priority=None, converted=False, industry=None,
               ids=None, map_search=False, sort='newest', offset=0, limit=50):
        needle = text.strip().casefold()
        sql = ' FROM entries'
        args, clauses = [], []
        if self.fts and len(needle) >= 3 and '\x00' not in needle:
            phrase = ('names : ' if map_search else '') + '"' + needle.replace('"', '""') + '"'
            if not (stage or priority or converted or industry) and ids is None and sort=='newest':
                # Count in the posting list and fetch the IDs of just this page. Do not
                # join and sort every matching document for a common word.
                count = self.db.execute('SELECT count(*) FROM terms WHERE terms MATCH ?', (phrase,)).fetchone()[0]
                hits = self.db.execute('''SELECT id FROM entries WHERE ordinal IN (
                    SELECT rowid FROM terms WHERE terms MATCH ? ORDER BY rowid LIMIT ? OFFSET ?
                    ) ORDER BY ordinal''', (phrase,limit,offset))
                return [hit[0] for hit in hits], count
            sql += ' JOIN terms ON terms.rowid=entries.ordinal'
            clauses.append('terms MATCH ?')
            args.append(phrase)
        if needle:
            clauses.append('instr(entries.names,?)' if map_search else
                           '(instr(entries.names,?) OR instr(entries.extra,?))')
            args.extend([needle] if map_search else [needle, needle])
        for key, value in [('state','converted' if converted else None), ('stage',stage),
                           ('priority',priority), ('industry',industry)]:
            if value is not None:
                clauses.append('industry_matches(industry,?)' if key=='industry' and value.startswith('segment:') else key+'=?')
                args.append(value)
        if ids is not None:
            key = 'enterprise' if map_search else 'id'
            clauses.append(key+' IN ('+','.join('?' for _ in ids)+')')
            args.extend(ids)
        if clauses:
            sql += ' WHERE ' + ' AND '.join(clauses)
        count = self.db.execute('SELECT count(*)'+sql,args).fetchone()[0] if clauses else self.size
        if not clauses and sort == 'newest':
            # Dense, immutable ordinals give deep pages the same seek as page one.
            rows = self.db.execute('SELECT id FROM entries WHERE ordinal>? ORDER BY ordinal LIMIT ?', (offset,limit))
        else:
            order = ("CASE priority WHEN 'high' THEN 0 WHEN 'normal' THEN 1 ELSE 2 END,"
                     if sort=='priority' else '')
            rows = self.db.execute('SELECT id'+sql+' ORDER BY '+order+'ordinal LIMIT ? OFFSET ?',
                                   (*args,limit,offset))
        return [r[0] for r in rows], count

    def ids_for_enterprises(self, candidates):
        return [row[0] for key in candidates for row in self.db.execute(
            'SELECT id FROM entries WHERE enterprise=?',(key,))]

    def industries(self):
        return [x[0] for x in self.db.execute('SELECT DISTINCT industry FROM entries ORDER BY industry')]


class DailyDirectory:
    def __init__(self, version, load, permitted):
        self.version = version
        self.load = load
        self.permitted = permitted
        self.lock = Lock()
        self.first = Lock()
        self.stop = Event()
        self.index = self.key = None
        self.error = False
        self.thread = None

    def _key(self, actor):
        return (actor.employee_id,actor.role,tuple(actor.countries),self.version())

    def _valid(self, key):
        return self.key == key and self.index is not None and monotonic() < self.index.until

    def _clear(self):
        if self.index is not None:
            self.index.db.close()
        self.index = self.key = None

    def ready_counts(self, actor):
        """Return only already-verified aggregates, never block session establishment."""
        if not self.lock.acquire(blocking=False):
            return None
        try:
            if not self._valid(self._key(actor)) or not self.index.complete:
                return None
            return dict(formal_leads=self.index.size,converted_leads=self.index.converted)
        finally:
            self.lock.release()

    def invalidate(self):
        with self.lock:
            self._clear()

    def expire(self):
        with self.lock:
            if self.index is not None and (monotonic() >= self.index.until or self.key[-1] != self.version()
                                           or not self.permitted()):
                self._clear()

    def close(self):
        self.stop.set()
        with self.lock:
            self._clear()
        if self.thread:
            self.thread.join(timeout=5)

    def _extend(self, actor, index, cursor):
        try:
            while cursor is not None and not self.stop.is_set():
                with self.lock:
                    if self.index is not index:
                        return
                if not self.permitted():
                    break
                rows, cursor, lifetime = self.load(actor,cursor,BATCH)
                with self.lock:
                    if self.index is not index:
                        return
                    if not self._valid(self._key(actor)):
                        break
                    index.until = min(index.until,monotonic()+lifetime)
                    index.append(rows,cursor is None)
            if cursor is None:
                return
        except Exception:
            # Do not log field data or return a known-incomplete total on source failures.
            with self.lock:
                if self.index is index:
                    self.error = True
        with self.lock:
            if self.index is index:
                self._clear()

    def read(self, actor, query):
        """Publish a generation only if its inputs survived the read unchanged."""
        with self.first:
            for _ in range(2):
                key = self._key(actor)
                with self.lock:
                    if self.error:
                        self.error = False
                        raise ApiError('formal_directory_unavailable',503)
                    if self._valid(key):
                        return query(self.index, None), key
                    self._clear()
                rows, cursor, lifetime = self.load(actor,None,BATCH)
                if self._key(actor) != key or lifetime <= 0:
                    continue
                with self.lock:
                    if self.stop.is_set():
                        break
                    index = SearchIndex()
                    index.until = min(index.until,monotonic()+lifetime)
                    index.append(rows,cursor is None)
                    self.key,self.index = key,index
                    if cursor is not None:
                        self.thread = Thread(target=self._extend,args=(actor,index,cursor),
                                             name='formal-directory',daemon=True)
                        self.thread.start()
                    return query(index,rows),key
        raise ApiError('formal_directory_changing',503)

    def check(self, actor, key):
        with self.lock:
            if key != self._key(actor) or not self._valid(key):
                raise ApiError('formal_directory_changing',503)
