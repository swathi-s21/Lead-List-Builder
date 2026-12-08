"""Database engine, schema, and shared company helpers."""
import json
from urllib.parse import urlparse

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

CONTACTED_OUTCOMES = ('Contacted', 'No response', 'Interested', 'Declined')
OUTREACH_STATES = ('Unknown', 'Not contacted') + CONTACTED_OUTCOMES
REVIEW_STATES = ('Candidate', 'Reviewed match', 'Rejected')
PROVENANCE = ('Unknown', 'Simulated', 'User supplied')
COMPANY_FIELDS = ('name', 'industry', 'size', 'location', 'funding', 'evidence', 'reason', 'signal')
UNKNOWN = ('', 'unknown', 'n/a')

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS companies(
        domain TEXT PRIMARY KEY, name TEXT, industry TEXT, size TEXT, location TEXT, funding TEXT,
        evidence TEXT, reason TEXT, signal TEXT, outreach TEXT DEFAULT 'Unknown', watch INTEGER DEFAULT 0,
        outreach_provenance TEXT DEFAULT 'Unknown', attempts INTEGER DEFAULT 0, demo_history INTEGER DEFAULT 0,
        review_status TEXT DEFAULT 'Candidate')""",
    'CREATE TABLE IF NOT EXISTS profiles(id INTEGER PRIMARY KEY, config TEXT)',
    """CREATE TABLE IF NOT EXISTS icp_reviews(
        profile_id INTEGER, domain TEXT, decision TEXT, evidence TEXT, reason TEXT, snapshot TEXT,
        reviewed_at TEXT, PRIMARY KEY(profile_id, domain))""",
    """CREATE TABLE IF NOT EXISTS business_signals(
        id INTEGER PRIMARY KEY, domain TEXT NOT NULL, title TEXT NOT NULL, source TEXT NOT NULL, date TEXT,
        kind TEXT, reason TEXT, reviewed INTEGER DEFAULT 0, UNIQUE(domain, source, title))""",
    """CREATE TABLE IF NOT EXISTS accessibility_scans(
        id INTEGER PRIMARY KEY, domain TEXT NOT NULL, url TEXT NOT NULL, scanned_at TEXT NOT NULL,
        status TEXT NOT NULL, result TEXT NOT NULL)""",
    'CREATE TABLE IF NOT EXISTS schedules(id INTEGER PRIMARY KEY, kind TEXT, profile_id INTEGER, domain TEXT, hours INTEGER, enabled INTEGER)',
    'CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, schedule_id INTEGER, started TEXT, finished TEXT, status TEXT, result TEXT)',
]
DATA_TABLES = ('runs', 'schedules', 'accessibility_scans', 'business_signals', 'icp_reviews', 'profiles', 'companies')


def connect(url: str) -> Engine:
    engine = create_engine(url)
    with engine.begin() as c:
        for statement in SCHEMA:
            c.execute(text(statement))
    return engine


def domain_of(value: str) -> str:
    value = (value or '').strip()
    try:
        host = urlparse(value if '://' in value else 'https://' + value).hostname or ''
    except ValueError:
        return ''
    return host.removeprefix('www.').lower()


def valid_url(value: str) -> bool:
    try:
        p = urlparse(value or '')
        return p.scheme in ('http', 'https') and bool(p.hostname)
    except ValueError:
        return False


def is_unknown(value) -> bool:
    return str(value or '').strip().lower() in UNKNOWN


def contacted(r: dict) -> bool:
    return r['outreach'] in CONTACTED_OUTCOMES or (r['attempts'] or 0) > 0


def eligible(r: dict) -> bool:
    """A company can be qualified for an ICP only if there's no recorded outreach."""
    return not r['demo_history'] and not r['attempts'] and r['outreach'] in ('Unknown', 'Not contacted')


def outreach_match(r: dict, mode: str) -> bool:
    c = contacted(r)
    return {
        'all': True,
        'exclude': not c,
        'contacted': c,
        'multiple': c and (r['attempts'] or 0) >= 3,
        'signal': c and not is_unknown(r['signal']),
    }.get(mode, False)


def companies(engine: Engine) -> list[dict]:
    with engine.connect() as c:
        return [dict(r) for r in c.execute(text('SELECT * FROM companies ORDER BY name COLLATE NOCASE')).mappings()]


def company(engine: Engine, domain: str) -> dict | None:
    with engine.connect() as c:
        r = c.execute(text('SELECT * FROM companies WHERE domain=:d'), {'d': domain}).mappings().first()
    return dict(r) if r else None


def save_company(engine: Engine, row: dict) -> bool:
    """Insert a company; existing domains are never overwritten. Returns True if added."""
    d = domain_of(row.get('website') or row.get('domain') or '')
    if not d or '.' not in d or not (row.get('name') or '').strip():
        return False
    values = {f: (str(row.get(f) or '').strip() or 'Unknown') for f in COMPANY_FIELDS}
    with engine.begin() as c:
        result = c.execute(
            text('INSERT OR IGNORE INTO companies(domain,' + ','.join(COMPANY_FIELDS) + ') VALUES(:domain,'
                 + ','.join(':' + f for f in COMPANY_FIELDS) + ')'),
            dict(domain=d, **values),
        )
        return bool(result.rowcount)


def profile(engine: Engine, pid: int) -> dict | None:
    with engine.connect() as c:
        raw = c.execute(text('SELECT config FROM profiles WHERE id=:p'), {'p': pid}).scalar()
    return json.loads(raw) if raw else None


def profiles(engine: Engine) -> list[dict]:
    with engine.connect() as c:
        rows = c.execute(text('SELECT id, config FROM profiles ORDER BY id')).all()
    return [{'id': i, **json.loads(cfg)} for i, cfg in rows]


def csv_safe(value):
    """Neutralise spreadsheet formula injection in exported cells."""
    if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@', '\t', '\r')):
        return "'" + value
    return value
