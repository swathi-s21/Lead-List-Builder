"""Backend tests. Run from the project root: backend/.venv/bin/python -m unittest discover tests"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

TMP = tempfile.TemporaryDirectory()
os.environ['LEADS_DB_URL'] = 'sqlite:///' + TMP.name + '/import.db'  # keep module-level app off the real DB
for var in ('BRAVE_SEARCH_API_KEY', 'ANTHROPIC_API_KEY', 'OPENAI_API_KEY'):
    os.environ.pop(var, None)
os.environ['AI_PROVIDER'] = 'offline'
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

from fastapi.testclient import TestClient  # noqa: E402

import app as app_module  # noqa: E402
from qualification import assess  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.app = app_module.create_app('sqlite:///' + self.dir.name + '/t.db', scheduler=False)
        self.client = TestClient(self.app)

    def tearDown(self):
        self.app.state.engine.dispose()
        self.dir.cleanup()

    def get(self, path):
        r = self.client.get(path)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()


class Dataset(Base):
    def test_seeded_without_agencies(self):
        rows = self.get('/companies')
        self.assertEqual(len(rows), 45)  # 44 CSV companies + 1 outreach-only record
        self.assertFalse([r for r in rows if 'agenc' in (r['industry'] + r['reason']).lower()])
        self.assertEqual(sum(r['demo_history'] for r in rows), 12)

    def test_setup_is_idempotent(self):
        a = self.client.post('/demo/setup').json()
        self.assertEqual((a['added'], a['outreach_records']), (0, 0))
        self.assertEqual(len(self.get('/profiles')), 4)
        self.assertEqual(len(self.get('/companies')), 45)

    def test_reset_restores_dataset(self):
        domain = self.get('/companies')[0]['domain']
        self.client.patch('/companies/' + domain, json={'watch': 1})
        r = self.client.post('/demo/reset').json()
        self.assertEqual(r['added'], 44)  # CSV rows; outreach-only record added separately
        self.assertFalse(any(c['watch'] for c in self.get('/companies')))
        self.assertEqual(len(self.get('/profiles')), 4)

    def test_overview(self):
        o = self.get('/overview')
        self.assertEqual((o['repository'], o['candidates'], o['contacted']), (45, 33, 12))
        self.assertEqual(o['campaign']['emails_sent'], '~7,000')


class OfflineMode(Base):
    def test_status(self):
        s = self.get('/status')
        self.assertEqual((s['ai_provider'], s['ai_ready'], s['search'], s['mode']), ('offline', True, False, 'offline'))

    def test_recommendations_are_data_driven(self):
        r = self.client.post('/recommend', json={}).json()
        self.assertEqual(r['provider'], 'offline')
        industries = [s['industry'] for s in r['segments']]
        self.assertTrue(industries)
        self.assertFalse([i for i in industries if 'agenc' in i.lower()])
        known = {c['industry'] for c in self.get('/companies')}
        self.assertTrue(set(industries) <= known)
        self.assertTrue(all(s['candidates'] > 0 for s in r['segments']))
        self.assertEqual(r['segments'], sorted(r['segments'], key=lambda s: -s['candidates']))

    def test_live_endpoints_fail_cleanly(self):
        d = self.get('/companies')[0]['domain']
        for method, path, body in [('post', '/discover', {}), ('post', f'/enrichment/{d}', None),
                                   ('post', f'/radar/{d}/discover', None), ('post', '/demo/bulk-evidence', {'domains': [d]})]:
            r = getattr(self.client, method)(path, json=body)
            self.assertEqual(r.status_code, 503, path)
            self.assertIn('BRAVE_SEARCH_API_KEY', r.json()['detail'])


class Qualification(Base):
    def setUp(self):
        super().setUp()
        self.pid = self.get('/profiles')[0]['id']  # Education, government & health platforms

    def test_ranges(self):
        self.assertEqual(assess({'size': '50-100'}, {'size': '20-500'})['size'], 'Potential match')
        self.assertEqual(assess({'size': '501-1000'}, {'size': '20-500'})['size'], 'Outside range')
        self.assertEqual(assess({'size': 'Unknown'}, {'size': '20-500'})['size'], 'Unknown')

    def test_listing_excludes_contacted(self):
        q = self.get(f'/qualification/{self.pid}')
        self.assertEqual(len(q['rows']), 33)
        self.assertNotIn('d2l.com', {r['domain'] for r in q['rows']})
        self.assertEqual((q['qualified'], q['target']), (0, 5))
        self.assertEqual(q['potential'], 8)  # uncontacted: 4 EdTech + 2 Gov + 2 Health

    def test_match_requires_evidence_then_exports(self):
        d = 'instructure.com'
        r = self.client.put(f'/qualification/{self.pid}/{d}', json={'decision': 'Match', 'evidence': {}, 'reason': ''})
        self.assertEqual(r.status_code, 422)
        self.assertIn('size', r.json()['detail'])
        self.client.patch('/companies/' + d, json={'size': '1000-5000'})
        ev = {k: 'https://instructure.com' for k in ('name', 'industry', 'size', 'location')}
        r = self.client.put(f'/qualification/{self.pid}/{d}', json={'decision': 'Match', 'evidence': ev, 'reason': 'LMS vendor'})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.get(f'/qualification/{self.pid}')['qualified'], 1)
        lines = self.client.get(f'/qualification/{self.pid}/export.csv').text.strip().splitlines()
        self.assertEqual(len(lines), 2)
        # Changing a core fact invalidates the decision.
        self.client.patch('/companies/' + d, json={'size': '5000+'})
        self.assertEqual(self.get(f'/qualification/{self.pid}')['qualified'], 0)

    def test_contacted_company_cannot_be_reviewed(self):
        r = self.client.put(f'/qualification/{self.pid}/d2l.com', json={'decision': 'Reject'})
        self.assertEqual(r.status_code, 404)


class Repository(Base):
    def test_import_dedupes(self):
        csv = 'name,website,industry\nAcme,https://acme.example,Retail software\nAcme dup,acme.example,Retail\n'
        r = self.client.post('/import', files={'file': ('f.csv', csv, 'text/csv')}).json()
        self.assertEqual((r['added'], r['skipped']), (1, 1))

    def test_export_filters_and_sanitises(self):
        self.client.patch('/companies/xero.com', json={'reason': '=HYPERLINK("x")'})
        text = self.client.get('/export', params={'industry': 'Accounting'}).text
        self.assertEqual(len(text.strip().splitlines()), 2)
        self.assertIn("'=HYPERLINK", text)

    def test_reviewed_match_validation(self):
        r = self.client.patch('/companies/xero.com', json={'review_status': 'Reviewed match'})
        self.assertEqual(r.status_code, 422)

    def test_radar_manual_signal_scoring(self):
        r = self.client.post('/radar/xero.com/signals', json={'title': 'New ACR published', 'source': 'https://xero.com/acr',
                                                              'reviewed': True, 'reason': 'Docs refresh'})
        self.assertEqual(r.json()['added'], 1)
        xero = next(c for c in self.get('/radar') if c['domain'] == 'xero.com')
        self.assertEqual(xero['opportunity_score'], 70)

    def test_save_profile_and_schedule(self):
        pid = self.client.post('/profiles', json={'industry': 'Retail software'}).json()['id']
        self.assertEqual(next(p for p in self.get('/profiles') if p['id'] == pid)['name'], 'Retail software')
        sid = self.client.post('/automation', json={'kind': 'discovery', 'profile_id': pid}).json()['id']
        s = self.get('/automation')['schedules'][0]
        self.assertEqual((s['id'], s['enabled'], s['target']), (sid, 0, 'Retail software'))


if __name__ == '__main__':
    unittest.main()
