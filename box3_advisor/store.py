"""
Local persistence for the dashboard's history view. SQLite via stdlib
sqlite3 — no extra dependency. One table per result type, keyed by a run
id + timestamp.

NOT YET IMPLEMENTED. Build once classify.py works and you want the
dashboard to retain history instead of losing results every restart (see
docs/LEVEL3_SPEC.md sections 7 and 10).
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .schema import ClassificationResult, Roadmap, SystemReviewResult

DB_PATH = Path("box3_advisor.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS classifications (
    run_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    subject TEXT NOT NULL,
    result_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS system_reviews (
    run_id TEXT PRIMARY KEY,
    classification_run_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    result_json TEXT NOT NULL,
    FOREIGN KEY (classification_run_id) REFERENCES classifications(run_id)
);
CREATE TABLE IF NOT EXISTS roadmaps (
    run_id TEXT PRIMARY KEY,
    system_review_run_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    result_json TEXT NOT NULL,
    FOREIGN KEY (system_review_run_id) REFERENCES system_reviews(run_id)
);
"""


def init_db(db_path: Path = DB_PATH) -> None:
    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# TODO: implement save_classification / save_system_review / save_roadmap
# (insert a new row, return the generated run_id) and list_* / get_*
# functions (for the dashboard's History page) following the pattern
# above. Keep it simple — this doesn't need an ORM for a single-user
# local tool.
