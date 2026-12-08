"""Brave web search, used only when BRAVE_SEARCH_API_KEY is configured."""
import requests
from fastapi import HTTPException

from settings import brave_key

OFFLINE_HINT = 'Live search is off (no BRAVE_SEARCH_API_KEY). In offline mode, import a CSV or enter evidence manually.'


def require_search() -> str:
    key = brave_key()
    if not key:
        raise HTTPException(503, OFFLINE_HINT)
    return key


def brave(query: str, count: int = 10, **params) -> list[dict]:
    key = require_search()
    try:
        res = requests.get('https://api.search.brave.com/res/v1/web/search', timeout=25,
                           headers={'X-Subscription-Token': key, 'Accept': 'application/json'},
                           params={'q': query, 'count': count, **params})
        res.raise_for_status()
        return res.json().get('web', {}).get('results', [])
    except (requests.RequestException, ValueError) as e:
        raise HTTPException(502, f'Search provider failed ({type(e).__name__}); retry later.')
