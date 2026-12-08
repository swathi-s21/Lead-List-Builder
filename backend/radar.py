"""Opportunity Radar: business signals per company, with heuristic scores."""
import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

import db
from search import brave, require_search

SEARCHES = [
    ('Accessibility', 'accessibility conformance report VPAT', 'Review potential audit or validation needs'),
    ('Product release', 'release notes redesign launch', 'Review changed workflows for accessibility regression testing'),
    ('Business change', 'funding expansion procurement contract', 'Investigate whether the change creates a relevant accessibility need'),
]


class Signal(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    source: str
    date: datetime.date | None = None
    kind: str = 'Other'
    reason: str = ''
    reviewed: bool = False


def signal_score(s: dict) -> int | None:
    """Heuristic: reviewed evidence, recency and a documented reason. Not a buying-intent prediction."""
    if not s['reviewed']:
        return None
    age = (datetime.date.today() - datetime.date.fromisoformat(s['date'])).days if s['date'] else None
    recency = 30 if age is not None and age <= 90 else 15 if age is not None and age <= 365 else 0
    return 50 + recency + (20 if (s['reason'] or '').strip() else 0)


def validate(s: Signal):
    if not db.valid_url(s.source):
        raise HTTPException(422, 'An http(s) evidence URL is required')
    if s.date and s.date > datetime.date.today():
        raise HTTPException(422, 'Signal date cannot be in the future')


def router(engine):
    api = APIRouter()

    def need_company(d: str) -> dict:
        r = db.company(engine, d)
        if not r:
            raise HTTPException(404, 'Company not found')
        return r

    def store(d: str, s: Signal) -> int:
        validate(s)
        with engine.begin() as c:
            return c.execute(text('INSERT OR IGNORE INTO business_signals(domain,title,source,date,kind,reason,reviewed) '
                                  'VALUES(:domain,:title,:source,:date,:kind,:reason,:reviewed)'),
                             dict(domain=d, **s.model_dump(mode='json'))).rowcount

    @api.get('/radar')
    def radar():
        rows = db.companies(engine)
        with engine.connect() as c:
            signals = [dict(r) for r in c.execute(text('SELECT * FROM business_signals ORDER BY date DESC, id DESC')).mappings()]
        for r in rows:
            r['signals'] = [dict(s, score=signal_score(s)) for s in signals if s['domain'] == r['domain']]
            r['fit_score'] = {'Candidate': None, 'Reviewed match': 100}.get(r['review_status'], 0)
            scores = [s['score'] for s in r['signals'] if s['score'] is not None]
            r['opportunity_score'] = max(scores) if scores else None
        return rows

    @api.post('/radar/{d}/signals')
    def add(d: str, s: Signal):
        need_company(d)
        return {'added': store(d, s)}

    @api.patch('/radar/{d}/signals/{sid}')
    def edit(d: str, sid: int, s: Signal):
        need_company(d)
        validate(s)
        with engine.begin() as c:
            n = c.execute(text('UPDATE business_signals SET title=:title,source=:source,date=:date,kind=:kind,'
                               'reason=:reason,reviewed=:reviewed WHERE domain=:domain AND id=:id'),
                          dict(domain=d, id=sid, **s.model_dump(mode='json'))).rowcount
        if not n:
            raise HTTPException(404, 'Signal not found')
        return {'ok': True}

    @api.post('/radar/{d}/discover')
    def discover(d: str):
        r = need_company(d)
        require_search()
        added = 0
        for kind, query, reason in SEARCHES:
            for item in brave(f'"{r["name"]}" {query}', count=10, freshness='py'):
                if item.get('url') and item.get('title'):
                    added += store(d, Signal(title=item['title'][:500], source=item['url'], kind=kind, reason=reason))
        return {'added': added, 'note': 'Unreviewed search candidates. Confirm relevance and event date manually.'}

    return api, discover
