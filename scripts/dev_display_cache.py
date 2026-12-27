"""Short-lived, host-local display projections, never an authority for writes."""
from datetime import datetime, timedelta, timezone
from threading import Lock
from uuid import uuid4
import os
import re
import time
import sqlite3

from verdantrock_leads.api.auth import ApiError

# Include deadlines nested in source receipts and grants. No business fields
# or revision IDs leave the host as part of the display generation.
_DATE=re.compile(r'"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d))"')


def next_boundary(owner,records,now):
    local=now.astimezone(timezone(timedelta(hours=8)))
    until=(local+timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
    with owner.service.connect() as db:
        for value, in db.execute("""SELECT value FROM objects WHERE kind NOT IN
                ('lead_fusion_score_snapshot') AND value LIKE '%-%-%T%:%'"""):
            for token in _DATE.findall(value):
                try:stamp=datetime.fromisoformat(token)
                except ValueError:continue
                if now<stamp<until:until=stamp
    if records:
        with records.connect() as db:
            for key,sealed in db.execute('SELECT key,sealed FROM restrictions'):
                stamp=datetime.fromisoformat(records.open(key+':rule',sealed)['effective'])
                if now<stamp<until:until=stamp
    return until


def contents(folders):
    # One directory enumeration per source, not a second open or decryption of each file.
    out=[]
    for path in folders:
        if path.is_symlink() or path.is_junction():raise ValueError('unsafe_path')
        try:
            with os.scandir(path) as entries:
                files=[]
                for item in entries:
                    if not item.name.endswith(('.dpapi','.sqlite3','.geojson','.zip')):continue
                    stat=item.stat(follow_symlinks=False)
                    files.append((item.name,stat.st_mtime_ns,stat.st_size,stat.st_mode))
                out.append(tuple(sorted(files)))
        except FileNotFoundError:out.append(None)
    return tuple(out)


class DisplayWindow:
    """One owner, one workspace, fixed set of views. No caching of errors or partial reads."""
    def __init__(self,version,permitted,boundary,*,clock=None,ttl=120):
        self.version,self.permitted,self.boundary=version,permitted,boundary
        self.clock=clock or (lambda:datetime.now(timezone.utc))
        self.ttl=ttl
        self.lock=Lock()
        self.lanes={k:Lock() for k in ('my','cn','vn','map')}
        self.items={}
        self.stamp=None
        self.token=None

    def clear(self):
        with self.lock:
            self.items.clear()
            self.token=None

    def state(self):
        if not self.permitted():
            self.clear()
            raise ApiError('owner_session_required',401)
        with self.lock:
            stamp=self.version()
            now=self.clock()
            if (self.token is None or self.stamp!=stamp or now<self.started or now>=self.deadline
                    or time.monotonic()>=self.stop):
                self.items.clear()
                self.token=None
                self.started=now
                self.deadline=min(now+timedelta(seconds=self.ttl),self.boundary(now))
                self.stop=time.monotonic()+self.ttl
                self.stamp=stamp
                self.token=uuid4().hex
            return self.token,self.deadline

    def expire(self):
        try:self.state()
        except (ApiError,OSError,ValueError,sqlite3.Error):self.clear()

    def read(self,key,build,*,fresh=False):
        with self.lanes[key]:
            # A refresh or withdrawal can happen during a slow cold read.
            # Never return that old projection if the source changed underneath it.
            for _ in range(2):
                token,_=self.state()
                with self.lock:
                    hit=self.items.get(key)
                    if not fresh and hit and hit[0]==token:return hit[1]
                    self.items.pop(key,None)
                data=build()
                current,_=self.state()
                if current==token:
                    with self.lock:
                        if self.token==token:
                            self.items[key]=(token,data)
                            return data
            raise ApiError('formal_directory_changing',503)


def worker_revision(path):
    """Exclude foreground view traffic, never grants, stop flags or collection work."""
    from hashlib import sha256
    from contextlib import closing
    digest=sha256()
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=3)) as db:
        db.execute('BEGIN')
        tables={s for s, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for name in ('worker_meta','worker_sources','worker_authorizations','worker_collection_grants','worker_emergency'):
            if name in tables:
                for row in db.execute('SELECT * FROM '+name):
                    digest.update(repr(row).encode())
        if 'provider_usage' in tables:
            for row in db.execute("""SELECT id,status FROM provider_usage
                    WHERE provider NOT IN ('openfreemap','photon_interactive','valhalla_interactive','geonames_cities')
                    ORDER BY id"""):
                digest.update(repr(row).encode())
        for name in ('worker_plans','worker_runs','worker_provider_runs','worker_collection_tasks'):
            if name in tables:
                for row in db.execute('SELECT id,revision FROM '+name if name=='worker_plans'
                                      else 'SELECT count(*) FROM '+name):
                    digest.update(repr(row).encode())
    return digest.digest()
