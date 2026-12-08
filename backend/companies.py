"""Company repository, ICP profiles, recommendations, import/export and overview."""
import csv
import io
import json

from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import text

import dataset
import db
import intelligence
import settings
from search import brave

EDITABLE = ('name', 'industry', 'size', 'location', 'funding', 'reason', 'evidence', 'signal', 'outreach', 'watch',
            'attempts', 'outreach_provenance', 'review_status')
EXPORT_FIELDS = ['name', 'website', 'domain', 'industry', 'size', 'location', 'funding', 'evidence', 'reason', 'signal',
                 'outreach', 'watch', 'outreach_provenance', 'attempts', 'demo_history', 'review_status', 'signal_count',
                 'reviewed_signal_count', 'latest_signal_source', 'scan_status', 'scan_date', 'scan_url',
                 'critical', 'serious', 'moderate', 'minor']


class ICP(BaseModel):
    name: str = ''
    industry: str = ''
    location: str = ''
    size: str = ''
    funding: str = ''
    query: str = ''
    outreach_filter: str = 'exclude'
    capabilities: str = 'Accessibility audit, remediation, validation, monitoring, VPAT / ACR'
    target: int = Field(default=10, ge=1, le=500)


def text_filter(r: dict, **criteria: str) -> bool:
    """Each criterion is a comma-separated list; a company matches if its value contains any term."""
    def hit(value, terms: str) -> bool:
        options = [t.strip().lower() for t in terms.split(',') if t.strip()]
        return not options or any(t in str(value or '').lower() for t in options)
    return all(hit(r[k], v) for k, v in criteria.items())


def router(engine) -> APIRouter:
    api = APIRouter()

    @api.get('/status')
    def status():
        return settings.capabilities()

    @api.get('/overview')
    def overview():
        rows = db.companies(engine)
        return {
            'repository': len(rows),
            'candidates': sum(db.eligible(r) for r in rows),
            'contacted': sum(db.contacted(r) for r in rows),
            'demo_history': sum(bool(r['demo_history']) for r in rows),
            'signals': sum(not db.is_unknown(r['signal']) for r in rows),
            'industries': intelligence.summarise(rows),
            'campaign': dataset.campaign_history(),
        }

    @api.get('/companies')
    def list_companies():
        return db.companies(engine)

    @api.patch('/companies/{domain}')
    def update(domain: str, values: dict):
        existing = db.company(engine, domain)
        if not existing:
            raise HTTPException(404, 'Company not found')
        v = {k: values[k] for k in EDITABLE if k in values}
        if 'review_status' in v and v['review_status'] not in db.REVIEW_STATES:
            raise HTTPException(422, 'Invalid review status')
        if 'outreach' in v and v['outreach'] not in db.OUTREACH_STATES:
            raise HTTPException(422, 'Invalid outreach status')
        if 'outreach_provenance' in v and v['outreach_provenance'] not in db.PROVENANCE:
            raise HTTPException(422, 'Invalid provenance')
        if 'attempts' in v and (type(v['attempts']) is not int or v['attempts'] < 0):
            raise HTTPException(422, 'Attempts must be a non-negative whole number')
        if v.get('review_status') == 'Reviewed match' and any(
                db.is_unknown(v.get(k, existing[k])) for k in ('name', 'industry', 'size', 'location', 'evidence')):
            raise HTTPException(422, 'Complete name, industry, size, location and evidence before marking a reviewed match')
        if v:
            with engine.begin() as c:
                c.execute(text('UPDATE companies SET ' + ','.join(f'{k}=:{k}' for k in v) + ' WHERE domain=:d'), dict(v, d=domain))
        return {'ok': True}

    @api.post('/import')
    async def import_csv(file: UploadFile):
        try:
            rows = list(csv.DictReader(io.StringIO((await file.read()).decode('utf-8-sig'))))
        except UnicodeDecodeError:
            raise HTTPException(422, 'CSV must be UTF-8 text')
        added = sum(db.save_company(engine, r) for r in rows)
        return {'added': added, 'skipped': len(rows) - added}

    @api.post('/discover')
    def discover(p: ICP):
        added = 0
        for offset in range(3):
            for r in brave(f'{p.query} {p.location}'.strip(), count=20, offset=offset):
                added += db.save_company(engine, {'website': r.get('url', ''), 'name': r.get('title', ''),
                                                  'evidence': r.get('url', ''), 'reason': r.get('description', '')})
        return {'added': added, 'note': 'Search results are unverified candidates; confirm identity and ICP fit.'}

    @api.post('/recommend')
    def recommend(p: ICP):
        try:
            provider, segments = intelligence.recommend(p.capabilities, db.companies(engine))
        except intelligence.RecommendError as e:
            raise HTTPException(502, f'Market analysis failed: {e}')
        return {'provider': provider, 'segments': segments}

    @api.get('/profiles')
    def list_profiles():
        return db.profiles(engine)

    @api.post('/profiles')
    def save_profile(p: ICP):
        config = p.model_dump()
        config['name'] = config['name'].strip() or config['industry'] or config['query'] or 'Untitled ICP'
        with engine.begin() as c:
            pid = c.execute(text('INSERT INTO profiles(config) VALUES(:v)'), {'v': json.dumps(config)}).lastrowid
        return {'saved': True, 'id': pid}

    @api.get('/export')
    def export(industry: str = '', location: str = '', size: str = '', funding: str = '',
               outreach_filter: str = 'exclude', view: str = 'Companies', review_status: str = ''):
        rows = [r for r in db.companies(engine)
                if text_filter(r, industry=industry, location=location, size=size, funding=funding)
                and (not review_status or r['review_status'] == review_status)
                and db.outreach_match(r, outreach_filter)
                and (view != 'Watchlist' or r['watch'])]
        with engine.connect() as c:
            signals = [dict(x) for x in c.execute(text('SELECT * FROM business_signals ORDER BY id DESC')).mappings()]
            scans = [dict(x) for x in c.execute(text('SELECT * FROM accessibility_scans ORDER BY id DESC')).mappings()]
        out = io.StringIO()
        w = csv.DictWriter(out, fieldnames=EXPORT_FIELDS, extrasaction='ignore')
        w.writeheader()
        for r in rows:
            ss = [x for x in signals if x['domain'] == r['domain']]
            sc = next((x for x in scans if x['domain'] == r['domain']), None)
            counts = json.loads(sc['result']).get('counts', {}) if sc else {}
            r.update(website='https://' + r['domain'], signal_count=len(ss),
                     reviewed_signal_count=sum(bool(x['reviewed']) for x in ss),
                     latest_signal_source=ss[0]['source'] if ss else '',
                     scan_status=sc['status'] if sc else 'Not assessed', scan_date=sc['scanned_at'] if sc else '',
                     scan_url=sc['url'] if sc else '', **{k: counts.get(k, '') for k in ('critical', 'serious', 'moderate', 'minor')})
            w.writerow({k: db.csv_safe(v) for k, v in r.items()})
        return StreamingResponse(iter([out.getvalue()]), media_type='text/csv',
                                 headers={'Content-Disposition': 'attachment; filename=leads.csv'})

    return api, discover
