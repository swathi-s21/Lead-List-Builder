"""Per-ICP qualification: advisory criteria checks, recorded decisions, export."""
import csv
import datetime
import io
import json
import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import text

import db
from search import brave

FIELDS = ('name', 'industry', 'size', 'location')
DECISIONS = ('Match', 'Reject', 'Pending')


class Review(BaseModel):
    decision: str
    evidence: dict[str, str] = {}
    reason: str = ''


def _norm(v) -> str:
    return str(v or '').lower().strip()


def _terms(target: str) -> list[str]:
    return [x.strip() for x in re.split(r'\s+or\s+|,|;', target) if x.strip()]


def _bounds(s: str):
    m = re.fullmatch(r'\s*(\d+)\s*(?:[-–]\s*(\d+))?\s*(?:\+|employees)?\s*', s.replace(',', ''))
    return (int(m[1]), int(m[2] or m[1])) if m else None


def assess(row: dict, icp: dict) -> dict:
    """Advisory comparison of a company against ICP criteria. Never approves automatically."""
    checks = {}
    for k in ('industry', 'location', 'funding'):
        target, actual = _norm(icp.get(k)), _norm(row.get(k))
        if not target:
            checks[k] = 'Optional'
        elif actual in db.UNKNOWN:
            checks[k] = 'Unknown'
        else:
            checks[k] = 'Potential match' if any(t in actual for t in _terms(target)) else 'Review needed'
    target, actual = _norm(icp.get('size')), _norm(row.get('size'))
    a, b = _bounds(actual), _bounds(target)
    if not target:
        checks['size'] = 'Optional'
    elif not a or not b:
        checks['size'] = 'Unknown'
    elif b[0] <= a[0] <= a[1] <= b[1]:
        checks['size'] = 'Potential match'
    elif a[1] < b[0] or a[0] > b[1]:
        checks['size'] = 'Outside range'
    else:
        checks['size'] = 'Review needed'
    return checks


def fingerprint(r: dict) -> str:
    return json.dumps({k: r[k] for k in FIELDS}, sort_keys=True)


def router(engine) -> tuple[APIRouter, callable]:
    api = APIRouter()

    def icp(pid: int) -> dict:
        p = db.profile(engine, pid)
        if p is None:
            raise HTTPException(404, 'Saved ICP not found')
        return p

    def listing(pid: int) -> list[dict]:
        p = icp(pid)
        with engine.connect() as c:
            reviews = {r['domain']: dict(r) for r in
                       c.execute(text('SELECT * FROM icp_reviews WHERE profile_id=:p'), {'p': pid}).mappings()}
        rows = []
        for r in db.companies(engine):
            if not db.eligible(r):
                continue
            q = reviews.get(r['domain'])
            # A decision is invalidated if the company's core facts changed since it was recorded.
            decision = q['decision'] if q and q['snapshot'] == fingerprint(r) else 'Pending'
            rows.append({**r, 'decision': decision, 'checks': assess(r, p),
                         'field_evidence': json.loads(q['evidence']) if q else {},
                         'qualification_reason': q['reason'] if q else ''})
        return rows

    @api.get('/qualification/{pid}')
    def get(pid: int):
        p = icp(pid)
        rows = listing(pid)
        target = int(p.get('target') or 10)
        qualified = sum(r['decision'] == 'Match' for r in rows)
        return {'profile': p, 'rows': rows, 'qualified': qualified,
                'rejected': sum(r['decision'] == 'Reject' for r in rows),
                'potential': sum(r['checks']['industry'] == 'Potential match' for r in rows),
                'target': target, 'remaining': max(0, target - qualified)}

    @api.put('/qualification/{pid}/{domain}')
    def review(pid: int, domain: str, v: Review):
        icp(pid)
        r = db.company(engine, domain)
        if not r or not db.eligible(r):
            raise HTTPException(404, 'Eligible company not found (companies with recorded outreach are excluded)')
        if v.decision not in DECISIONS:
            raise HTTPException(422, 'Invalid decision')
        if v.decision == 'Match':
            missing = [k for k in FIELDS if db.is_unknown(r[k])]
            no_url = [k for k in FIELDS if not db.valid_url(v.evidence.get(k, ''))]
            if missing or no_url or not v.reason.strip():
                parts = []
                if missing: parts.append('fill in ' + ', '.join(missing))
                if no_url: parts.append('add evidence URLs for ' + ', '.join(no_url))
                if not v.reason.strip(): parts.append('write a fit rationale')
                raise HTTPException(422, 'To record a Match: ' + '; '.join(parts) + '.')
        with engine.begin() as c:
            c.execute(text('INSERT OR REPLACE INTO icp_reviews VALUES(:p,:d,:v,:e,:r,:s,:t)'),
                      dict(p=pid, d=domain, v=v.decision, e=json.dumps(v.evidence), r=v.reason, s=fingerprint(r),
                           t=datetime.datetime.now(datetime.timezone.utc).isoformat()))
        return {'ok': True}

    @api.get('/qualification/{pid}/export.csv')
    def export(pid: int):
        fields = ['name', 'website', 'industry', 'size', 'location', 'qualification_reason', 'field_evidence',
                  'outreach', 'outreach_provenance']
        out = io.StringIO()
        w = csv.DictWriter(out, fieldnames=fields, extrasaction='ignore')
        w.writeheader()
        for r in listing(pid):
            if r['decision'] == 'Match':
                r.update(website='https://' + r['domain'], field_evidence=json.dumps(r['field_evidence']))
                w.writerow({k: db.csv_safe(r[k]) for k in fields})
        return StreamingResponse(iter([out.getvalue()]), media_type='text/csv',
                                 headers={'Content-Disposition': f'attachment; filename=icp-{pid}-matches.csv'})

    @api.post('/enrichment/{domain}')
    def enrich(domain: str):
        if not db.company(engine, domain):
            raise HTTPException(404, 'Company not found')
        results = {}
        for field, query in [('name', 'official company website'), ('industry', 'services industry'),
                             ('size', 'employee count company size'), ('location', 'headquarters office location')]:
            results[field] = [{'title': x.get('title', ''), 'url': x.get('url', ''), 'snippet': x.get('description', '')}
                              for x in brave(f'"{domain}" {query}', count=5) if db.valid_url(x.get('url', ''))]
        return results

    return api, enrich
