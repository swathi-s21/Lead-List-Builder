"""Market-segment recommendations.

Offline mode (default) analyses the company repository itself: it groups
companies by industry, counts uncontacted candidates and known locations, and
explains each segment's relevance to the product capabilities. It is
deterministic and needs no network access.

AI_PROVIDER=claude or openai sends the same repository summary to a model.
"""
import json
import os
from collections import Counter

import requests

import db
from settings import ai_provider

FIELDS = ('industry', 'strategy', 'reason', 'query', 'location', 'size', 'funding')
ACCESSIBILITY_TERMS = ('accessib', 'vpat', 'acr', 'wcag', 'audit', 'remediation', '508')

# (keywords in industry name, strategy, why the segment is relevant to an accessibility product)
SEGMENT_RULES = [
    (('education', 'edtech', 'learning', 'certification'), 'Procurement',
     'Education buyers commonly ask vendors for accessibility conformance documentation (VPAT / ACR) during procurement.'),
    (('government', 'govtech', 'public'), 'Procurement',
     'Public-sector contracts often carry accessibility requirements, so vendors need audits and conformance reports.'),
    (('health',), 'Problem-based',
     'Patient-facing portals, booking and intake flows must be usable by people with disabilities.'),
    (('financial', 'fintech', 'bank', 'credit', 'payments'), 'Problem-based',
     'Onboarding, account and payment journeys are customer-critical in a regulated sector.'),
    (('testing', 'qa'), 'Partnership',
     'Testing vendors could integrate or resell accessibility audits and validation for their own clients.'),
    (('software', 'saas', 'commerce', 'technology', 'retail', 'hospitality', 'property', 'restaurant'), 'Problem-based',
     'Customer-facing web apps; enterprise customers increasingly request accessibility conformance reports.'),
]


class RecommendError(Exception):
    pass


def summarise(rows: list[dict]) -> list[dict]:
    """Per-industry repository statistics, most uncontacted candidates first."""
    groups: dict[str, list[dict]] = {}
    for r in rows:
        if not db.is_unknown(r['industry']):
            groups.setdefault(r['industry'], []).append(r)
    out = []
    for industry, members in groups.items():
        open_ = [r for r in members if db.eligible(r)]
        locations = Counter(r['location'] for r in open_ if not db.is_unknown(r['location']))
        out.append({
            'industry': industry,
            'total': len(members),
            'candidates': len(open_),
            'contacted': sum(db.contacted(r) for r in members),
            'locations': [loc for loc, _ in locations.most_common(3)],
        })
    return sorted(out, key=lambda s: (-s['candidates'], s['industry']))


def offline(capabilities: str, rows: list[dict], limit: int = 6) -> list[dict]:
    accessibility = any(t in capabilities.lower() for t in ACCESSIBILITY_TERMS)
    results = []
    for s in summarise(rows):
        if not s['candidates']:
            continue
        name = s['industry'].lower()
        strategy, why = next(((st, w) for keys, st, w in SEGMENT_RULES if any(k in name for k in keys)),
                             ('Exploratory', 'Segment present in the repository.'))
        if not accessibility:
            strategy, why = 'Exploratory', f'Validate fit against the supplied capabilities: {capabilities.strip() or "none given"}.'
        contacted = f"; {s['contacted']} already contacted" if s['contacted'] else ''
        results.append({
            'industry': s['industry'],
            'strategy': strategy,
            'reason': f"{why} Repository: {s['candidates']} uncontacted candidate{'s' if s['candidates'] != 1 else ''}{contacted}.",
            'query': f"{s['industry']} company accessibility",
            'location': ', '.join(s['locations'][:2]),
            'size': '',
            'funding': '',
            'candidates': s['candidates'],
            'contacted': s['contacted'],
        })
        if len(results) >= limit:
            break
    return results


def _prompt(capabilities: str, rows: list[dict]) -> str:
    summary = '; '.join(f"{s['industry']} ({s['candidates']} uncontacted, {s['contacted']} contacted)" for s in summarise(rows))
    return ('Return only a JSON array of 5 objects with string fields industry, strategy, reason, query, location, size, funding. '
            'Recommend distinct customer segments and web search queries for this product. Prefer segments with uncontacted '
            'candidates in the repository. Do not invent companies or evidence. '
            f'Product capabilities: {capabilities}. Repository segments: {summary}.')


def _api_error(res: requests.Response) -> str:
    try:
        body = res.json()
        msg = (body.get('error') or {}).get('message') if isinstance(body.get('error'), dict) else body.get('error')
    except ValueError:
        msg = None
    return f'HTTP {res.status_code}: {msg or res.reason}'


def live(provider: str, capabilities: str, rows: list[dict]) -> list[dict]:
    model = os.getenv('AI_MODEL')
    prompt = _prompt(capabilities, rows)
    try:
        if provider == 'claude':
            key = os.getenv('ANTHROPIC_API_KEY')
            if not key or not model:
                raise RecommendError('Set ANTHROPIC_API_KEY and AI_MODEL, or use AI_PROVIDER=offline.')
            res = requests.post('https://api.anthropic.com/v1/messages', timeout=60,
                                headers={'x-api-key': key, 'anthropic-version': '2023-06-01'},
                                json={'model': model, 'max_tokens': 2500, 'messages': [{'role': 'user', 'content': prompt}]})
            if not res.ok:
                raise RecommendError('Claude API ' + _api_error(res))
            raw = res.json()['content'][0]['text']
        elif provider == 'openai':
            key = os.getenv('OPENAI_API_KEY')
            if not key or not model:
                raise RecommendError('Set OPENAI_API_KEY and AI_MODEL, or use AI_PROVIDER=offline.')
            res = requests.post('https://api.openai.com/v1/chat/completions', timeout=60,
                                headers={'Authorization': 'Bearer ' + key},
                                json={'model': model, 'messages': [{'role': 'user', 'content': prompt}]})
            if not res.ok:
                raise RecommendError('OpenAI API ' + _api_error(res))
            raw = res.json()['choices'][0]['message']['content']
        else:
            raise RecommendError(f'Unsupported AI_PROVIDER "{provider}". Use offline, claude or openai.')
    except requests.RequestException as e:
        raise RecommendError(f'AI provider unreachable: {type(e).__name__}')
    raw = raw.strip().removeprefix('```json').removeprefix('```').removesuffix('```').strip()
    try:
        data = json.loads(raw)
    except ValueError:
        raise RecommendError('AI response was not valid JSON')
    if not isinstance(data, list) or not data or any(
            not isinstance(r, dict) or any(not isinstance(r.get(k), str) for k in FIELDS) for r in data):
        raise RecommendError('AI response did not match the expected format')
    return [{k: r[k] for k in FIELDS} for r in data[:10]]


def recommend(capabilities: str, rows: list[dict]) -> tuple[str, list[dict]]:
    provider = ai_provider()
    if provider == 'offline':
        return provider, offline(capabilities, rows)
    return provider, live(provider, capabilities, rows)
