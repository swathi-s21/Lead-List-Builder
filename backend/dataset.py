"""Demo dataset: company CSV, simulated outreach history, and starter ICPs.

All files live in ../demo so the dataset can be inspected or replaced without
touching code. Loading is idempotent: re-running it never duplicates or
overwrites records.
"""
import csv
import json

from sqlalchemy import text
from sqlalchemy.engine import Engine

import db
from settings import DEMO_DIR

COMPANIES_CSV = DEMO_DIR / 'companies.csv'
OUTREACH_CSV = DEMO_DIR / 'outreach_history.csv'
ICPS_JSON = DEMO_DIR / 'icps.json'
CAMPAIGN_JSON = DEMO_DIR / 'campaign_history.json'


def read_csv(path) -> list[dict]:
    with open(path, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def campaign_history() -> dict:
    return json.loads(CAMPAIGN_JSON.read_text())


def load_companies(engine: Engine) -> int:
    return sum(db.save_company(engine, r) for r in read_csv(COMPANIES_CSV))


def apply_outreach_history(engine: Engine) -> int:
    """Mark companies with recorded (simulated) outreach. Adds the company if it isn't in the CSV."""
    applied = 0
    for r in read_csv(OUTREACH_CSV):
        d = db.domain_of(r['website'])
        db.save_company(engine, {
            'name': r['name'], 'website': r['website'], 'industry': r['industry'], 'evidence': r['website'],
            'reason': 'Recorded in outreach history; product fit unverified.',
        })
        with engine.begin() as c:
            applied += c.execute(text(
                "UPDATE companies SET outreach=:o, attempts=:a, outreach_provenance=:p, demo_history=1 "
                "WHERE domain=:d AND demo_history=0"
            ), dict(o=r['outcome'], a=int(r['attempts']), p=r['provenance'], d=d)).rowcount
    return applied


def ensure_icps(engine: Engine) -> list[int]:
    """Create the starter ICPs if missing (matched by name). Returns their ids in file order."""
    ids = []
    existing = {p.get('name'): p['id'] for p in db.profiles(engine)}
    for config in json.loads(ICPS_JSON.read_text()):
        if config['name'] in existing:
            ids.append(existing[config['name']])
            continue
        with engine.begin() as c:
            ids.append(c.execute(text('INSERT INTO profiles(config) VALUES(:v)'), {'v': json.dumps(config)}).lastrowid)
    return ids


def prepare(engine: Engine) -> dict:
    added = load_companies(engine)
    history = apply_outreach_history(engine)
    ids = ensure_icps(engine)
    return {'added': added, 'outreach_records': history, 'profile_ids': ids}


def reset(engine: Engine) -> dict:
    """Wipe all data and reload the demo dataset from scratch."""
    with engine.begin() as c:
        for table in db.DATA_TABLES:
            c.execute(text(f'DELETE FROM {table}'))
    return prepare(engine)


def seed_if_empty(engine: Engine) -> None:
    with engine.connect() as c:
        empty = not c.execute(text('SELECT 1 FROM companies LIMIT 1')).first()
    if empty:
        prepare(engine)
