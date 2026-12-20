"""Shared local and Pages assets. No visitor SQL enters the server."""
import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = {
    'charts.js': 'text/javascript',
    'analytics.html': 'text/html', 'analytics.css': 'text/css', 'analytics.js': 'text/javascript',
    'modeling.html': 'text/html', 'duck-engine.js': 'text/javascript',
    'vendor/duckdb.js': 'text/javascript', 'vendor/duckdb-browser-mvp.worker.js': 'text/javascript',
    'vendor/duckdb-mvp.wasm': 'application/wasm',
}


@lru_cache
def payload():
    from pipeline.analytics import build
    data = build()
    data['schema'] = ('players(player_id, signup_date, variant, country)\n'
                      'events(event_id, player_id, event_at, event_type, amount_cents, coins)')
    dbt = ROOT / 'analytics_dbt'
    data['sources'] = {
        str(path.relative_to(dbt)): path.read_text()
        for folder in ('models', 'macros', 'snapshots', 'tests')
        for path in sorted((dbt / folder).iterdir()) if path.suffix in ('.sql', '.yml')
    }
    return json.dumps(data, allow_nan=False).encode()
