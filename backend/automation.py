"""Paused-by-default recurring jobs (APScheduler, single process)."""
import datetime
import json
import threading
from typing import Literal

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

import db


class Schedule(BaseModel):
    kind: Literal['discovery', 'radar', 'accessibility']
    profile_id: int | None = None
    domain: str | None = None
    hours: int = Field(default=168, ge=1, le=720)
    enabled: bool = False


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


class Automation:
    def __init__(self, engine, discover, radar_discover, scan, ICP, ScanRequest):
        self.engine = engine
        self.jobs = {
            'discovery': lambda s: discover(ICP(**db.profile(engine, s['profile_id']))),
            'radar': lambda s: radar_discover(s['domain']),
            'accessibility': self._scan_job(scan, ScanRequest),
        }
        self.scheduler = BackgroundScheduler(timezone='UTC', job_defaults={'coalesce': True, 'max_instances': 1})
        self.lock = threading.Lock()
        with engine.begin() as c:
            c.execute(text("UPDATE runs SET status='Interrupted', finished=:t WHERE status='Running'"), {'t': now()})

    @staticmethod
    def _scan_job(scan, ScanRequest):
        def job(s):
            r = scan(s['domain'], ScanRequest())
            return {'status': r['status'], 'counts': r['result'].get('counts', {}), 'error': r['result'].get('error')}
        return job

    def get(self, i: int) -> dict:
        with self.engine.connect() as c:
            r = c.execute(text('SELECT * FROM schedules WHERE id=:i'), {'i': i}).mappings().first()
        if not r:
            raise HTTPException(404, 'Schedule not found')
        return dict(r)

    def run(self, i: int) -> dict:
        with self.lock:
            s = self.get(i)
            with self.engine.begin() as c:
                rid = c.execute(text("INSERT INTO runs(schedule_id,started,status) VALUES(:i,:t,'Running')"),
                                {'i': i, 't': now()}).lastrowid
            try:
                result = self.jobs[s['kind']](s)
                status = 'Failed' if result.get('status') == 'Failed' else 'Completed'
            except Exception as e:
                status, result = 'Failed', {'error': str(getattr(e, 'detail', e))[:500], 'note': 'Partial results may have been saved.'}
            with self.engine.begin() as c:
                c.execute(text('UPDATE runs SET finished=:t, status=:s, result=:r WHERE id=:i'),
                          dict(t=now(), s=status, r=json.dumps(result), i=rid))
            return {'id': rid, 'status': status, 'result': result}

    def register(self, s: dict):
        jid = str(s['id'])
        if self.scheduler.get_job(jid):
            self.scheduler.remove_job(jid)
        if s['enabled']:
            self.scheduler.add_job(self.run, 'interval', hours=s['hours'], args=[s['id']], id=jid, replace_existing=True)

    def start(self):
        with self.engine.connect() as c:
            for s in c.execute(text('SELECT * FROM schedules')).mappings():
                self.register(dict(s))
        self.scheduler.start()

    def stop(self):
        if self.scheduler.running:
            self.scheduler.shutdown(wait=True)

    def router(self) -> APIRouter:
        api = APIRouter()

        @api.get('/automation')
        def overview():
            with self.engine.connect() as c:
                schedules = [dict(r) for r in c.execute(text('SELECT * FROM schedules ORDER BY id DESC')).mappings()]
                runs = [dict(r) for r in c.execute(text('SELECT * FROM runs ORDER BY id DESC LIMIT 100')).mappings()]
            names = {p['id']: p.get('name') or p.get('industry') for p in db.profiles(self.engine)}
            for s in schedules:
                job = self.scheduler.get_job(str(s['id']))
                s['next_run'] = str(getattr(job, 'next_run_time', None) or '')
                s['target'] = names.get(s['profile_id'], f"ICP {s['profile_id']}") if s['kind'] == 'discovery' else s['domain']
            return {'schedules': schedules, 'runs': runs}

        @api.post('/automation')
        def create(s: Schedule):
            valid = db.profile(self.engine, s.profile_id) if s.kind == 'discovery' else db.company(self.engine, s.domain or '')
            if not valid:
                raise HTTPException(422, 'Select an existing ICP or company')
            with self.engine.begin() as c:
                i = c.execute(text('INSERT INTO schedules(kind,profile_id,domain,hours,enabled) '
                                   'VALUES(:kind,:profile_id,:domain,:hours,:enabled)'), s.model_dump()).lastrowid
            self.register(self.get(i))
            return {'id': i}

        @api.patch('/automation/{i}')
        def toggle(i: int, enabled: bool):
            self.get(i)
            with self.engine.begin() as c:
                c.execute(text('UPDATE schedules SET enabled=:e WHERE id=:i'), {'e': enabled, 'i': i})
            self.register(self.get(i))
            return {'ok': True}

        @api.post('/automation/{i}/run')
        def manual(i: int):
            return self.run(i)

        return api
