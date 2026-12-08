# Lead List Builder v1.0

Evidence-backed company discovery and ICP qualification for Wally AX. Runs fully **offline** by default:
no API keys are needed to run the demo.

## Start

```bash
./start.sh
```

Open http://localhost:5173. On first start the backend creates `backend/leads.db` and loads the demo dataset.
The script sets up the Python virtualenv and npm packages if they are missing. Ctrl+C stops both servers.

Manual start (two terminals):

```bash
cd backend && source .venv/bin/activate && python -m uvicorn app:app --workers 1
cd frontend && npm run dev
```

## Demo dataset (`demo/`)

| File | Contents |
|---|---|
| `companies.csv` | 44 companies from the public company feed: EdTech, HR tech, government, healthcare, fintech, SaaS, testing and others. Names and domains are real; firmographics are unverified, and every size is unknown. |
| `outreach_history.csv` | 12 companies with **simulated** prior outreach (no-response outcomes). They are excluded from qualification. |
| `icps.json` | Four starter ICPs: Education/government/health platforms, Financial services & fintech (UK & Europe), SaaS & commerce platforms, Software testing platforms (partnership). |
| `campaign_history.json` | Reported figures from the earlier campaign (~7,000 emails, industry coverage). |

Edit these files to change the demo. **Reset demo data** on the Demo Workspace screen wipes the database and reloads them.

## Demo walkthrough

1. **Demo Workspace**: the dataset and ICPs are already loaded. Pick an ICP and review the advisory checks.
2. **Overview**: repository by industry, plus the reported campaign history.
3. **Outreach History**: the 12 previously contacted companies.
4. **ICP Builder**: *Generate market opportunities*. Offline, this ranks the repository's industries by uncontacted candidates and explains each one's relevance. *Use as ICP*, then *Save ICP*.
5. **ICP Qualification**: choose a company, fill in the missing facts (size is always unknown), add evidence URLs and a rationale, then record **Match** or **Reject**.
6. Export that ICP's matches as CSV.
7. **Opportunity Radar**: add a reviewed signal manually and show its heuristic score.
8. **Accessibility**: scan a public homepage. This needs internet, Playwright and Chromium.
9. **Automation**: create a paused recurring schedule. No outreach is ever sent.

## Live features (optional)

The header shows which features are on. Features that are off are disabled with an explanation instead of failing.

| Feature | Enable with |
|---|---|
| Public search, evidence lookup, signal search | `BRAVE_SEARCH_API_KEY` |
| AI market analysis | `AI_PROVIDER=claude` + `AI_MODEL` + `ANTHROPIC_API_KEY` (or `openai` + `OPENAI_API_KEY`) |
| Accessibility scans | `backend/.venv/bin/python -m playwright install chromium` and `npm install` in `frontend` (axe-core) |

Set the variables before starting the backend.

## Tests

```bash
backend/.venv/bin/python -m unittest discover tests
cd frontend && npm run typecheck && npm run build
```

## Layout

```
backend/   app.py (app factory) · settings.py · db.py (schema + shared helpers) · dataset.py (demo data)
           companies.py · intelligence.py · qualification.py · demo.py · radar.py · accessibility.py · automation.py · search.py
frontend/  src/App.tsx · src/api.ts · src/components/ui.tsx · src/pages/*.tsx
demo/      dataset files (see above)
tests/     backend API tests
```

## Limitations

- This is a local tool with no authentication. Do not expose it publicly.
- Firmographics are unverified. Criteria checks are text hints, never automatic approval.
- Unknown outreach status is not proof of no prior contact.
- Accessibility results are preliminary automated checks, not a compliance determination. URL safety checks are best-effort, not a production SSRF boundary.
- Schedules run only while the backend runs (single worker), and missed runs are not replayed.
