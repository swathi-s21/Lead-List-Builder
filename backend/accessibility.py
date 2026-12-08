"""Automated WCAG checks of one public page per scan (Playwright + axe-core).

Results are preliminary and never a compliance determination. URL checks are
best-effort; this is a local tool, not a production SSRF boundary.
"""
import datetime
import ipaddress
import json
import re
import socket
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import text

import db
from settings import axe_path

WCAG_TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']
IMPACTS = ('critical', 'serious', 'moderate', 'minor')


class ScanRequest(BaseModel):
    path: str = '/'


def public_url(url: str) -> bool:
    try:
        p = urlparse(url)
        if p.scheme not in ('http', 'https') or not p.hostname or p.username or p.password or p.port not in (None, 80, 443):
            return False
        return all(ipaddress.ip_address(x[4][0]).is_global for x in socket.getaddrinfo(p.hostname, None))
    except (ValueError, OSError):
        return False


def run_axe(url: str) -> dict:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            context = browser.new_context(service_workers='block', accept_downloads=False)
            context.route('**/*', lambda route: route.continue_() if public_url(route.request.url) else route.abort())
            page = context.new_page()
            response = page.goto(url, wait_until='domcontentloaded', timeout=25000)
            if not response or response.status >= 400:
                raise RuntimeError(f'Page unavailable (HTTP {response.status if response else "no response"})')
            page.add_script_tag(path=str(axe_path()))
            page.set_default_timeout(15000)
            raw = page.evaluate(
                "async (tags) => await Promise.race([axe.run({runOnly:{type:'tag',values:tags}}),"
                "new Promise((_,reject)=>setTimeout(()=>reject(Error('Scan timed out')),20000))])", WCAG_TAGS)
            violations = [
                {k: v[k] for k in ('id', 'impact', 'description', 'help', 'helpUrl', 'tags') if k in v}
                | {'node_count': len(v['nodes']),
                   'nodes': [{'target': n['target'], 'summary': n.get('failureSummary', '')} for n in v['nodes'][:20]]}
                for v in raw['violations']]
            return {'violations': violations,
                    'counts': {s: sum(v.get('impact') == s for v in violations) for s in IMPACTS},
                    'incomplete': len(raw['incomplete']), 'passes': len(raw['passes']),
                    'final_url': page.url, 'engine': raw['testEngine']}
        finally:
            browser.close()


def router(engine):
    api = APIRouter()

    @api.get('/accessibility')
    def history():
        with engine.connect() as c:
            return [dict(r, result=json.loads(r['result']))
                    for r in c.execute(text('SELECT * FROM accessibility_scans ORDER BY id DESC')).mappings()]

    @api.post('/accessibility/{domain}/scan')
    def scan(domain: str, payload: ScanRequest):
        if not db.company(engine, domain):
            raise HTTPException(404, 'Company not found')
        if not re.fullmatch(r'[a-zA-Z0-9.-]+', domain) or not payload.path.startswith('/') \
                or payload.path.startswith('//') or '\\' in payload.path:
            raise HTTPException(422, 'Invalid company domain or page path')
        url = 'https://' + domain + payload.path
        if not axe_path().is_file():
            raise HTTPException(503, 'Scanning unavailable: run npm install in frontend (axe-core) or set AXE_CORE_PATH.')
        try:
            import playwright  # noqa: F401
        except ImportError:
            raise HTTPException(503, 'Scanning unavailable: install Playwright and Chromium.')
        if not public_url(url):
            raise HTTPException(422, 'A reachable public website is required (check the network connection)')
        stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
        try:
            result = run_axe(url)
            status = 'Issues detected' if result['violations'] else 'No automated issues detected'
        except Exception as e:
            status, result = 'Failed', {'error': str(e)[:500]}
        with engine.begin() as c:
            sid = c.execute(text('INSERT INTO accessibility_scans(domain,url,scanned_at,status,result) VALUES(:d,:u,:t,:s,:r)'),
                            dict(d=domain, u=url, t=stamp, s=status, r=json.dumps(result))).lastrowid
            if status == 'Issues detected':
                c.execute(text('INSERT OR IGNORE INTO business_signals(domain,title,source,date,kind,reason,reviewed) '
                               'VALUES(:d,:title,:url,:date,:kind,:reason,0)'),
                          dict(d=domain, title=f'Automated accessibility findings (scan {sid})', url=url, date=stamp[:10],
                               kind='Accessibility scan',
                               reason='Review detected barriers and consider a targeted audit or remediation. Manual validation required.'))
        return {'status': status, 'result': result}

    return api, scan
