"""Runtime configuration and capability detection.

The app is offline-first: everything works without credentials. Live features
(Brave search, Claude/OpenAI analysis, browser accessibility scans) switch on
only when their prerequisites are present, and the /status endpoint reports
which ones are available so the UI can disable the rest cleanly.
"""
import importlib.util
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO_DIR = ROOT / 'demo'
DEFAULT_DB_URL = os.getenv('LEADS_DB_URL') or 'sqlite:///' + str(Path(__file__).resolve().parent / 'leads.db')
FRONTEND_ORIGINS = ['http://localhost:5173', 'http://127.0.0.1:5173']


def ai_provider() -> str:
    return os.getenv('AI_PROVIDER', 'offline').strip().lower() or 'offline'


def brave_key() -> str | None:
    return os.getenv('BRAVE_SEARCH_API_KEY') or None


def axe_path() -> Path:
    return Path(os.getenv('AXE_CORE_PATH', str(ROOT / 'frontend/node_modules/axe-core/axe.min.js')))


def capabilities() -> dict:
    provider = ai_provider()
    ai_ready = provider == 'offline' or (
        provider == 'claude' and bool(os.getenv('ANTHROPIC_API_KEY')) and bool(os.getenv('AI_MODEL'))
    ) or (
        provider == 'openai' and bool(os.getenv('OPENAI_API_KEY')) and bool(os.getenv('AI_MODEL'))
    )
    scanning = axe_path().is_file() and importlib.util.find_spec('playwright') is not None
    return {
        'ai_provider': provider,
        'ai_ready': ai_ready,
        'search': brave_key() is not None,
        'scanning': scanning,
        'mode': 'offline' if provider == 'offline' and not brave_key() else 'live',
    }
