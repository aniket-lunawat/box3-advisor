"""
Local persistence for the dashboard's history view. SQLite via stdlib sqlite3.
One table per result type, keyed by a run id + timestamp.

The database lives in the project root, whatever folder the app is started
from. Set BOX3_DB_PATH to use a different file.
"""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .business import BusinessProfile
from .finance import FinancialModel
from .checker import CheckedDeepDive, CheckResult
from .deep_dive import DeepDive
from .evidence import EvidenceRegistry
from .schema import ClassificationResult, Roadmap, SystemReviewResult
from .value import ValueScore

SCHEMA = """
CREATE TABLE IF NOT EXISTS businesses (
    business_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    name TEXT NOT NULL,
    profile_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS classifications (
    run_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    subject TEXT NOT NULL,
    result_json TEXT NOT NULL,
    dossier_md TEXT NOT NULL DEFAULT ''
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
CREATE TABLE IF NOT EXISTS value_scores (
    run_id TEXT PRIMARY KEY,
    classification_run_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    result_json TEXT NOT NULL,
    FOREIGN KEY (classification_run_id) REFERENCES classifications(run_id)
);
CREATE TABLE IF NOT EXISTS deep_dives (
    run_id TEXT PRIMARY KEY,
    classification_run_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    report_json TEXT NOT NULL,
    check_json TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    rounds INTEGER NOT NULL,
    FOREIGN KEY (classification_run_id) REFERENCES classifications(run_id)
);
CREATE TABLE IF NOT EXISTS conversations (
    conversation_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    title TEXT NOT NULL,
    business_id TEXT,
    data_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS intelligence_reports (
    report_id TEXT PRIMARY KEY,
    conversation_id TEXT,
    created_at TEXT NOT NULL,
    entity_name TEXT NOT NULL,
    summary TEXT NOT NULL,
    report_json TEXT NOT NULL,
    check_json TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    task_json TEXT NOT NULL,
    rounds INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS financial_models (
    run_id TEXT PRIMARY KEY,
    classification_run_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    result_json TEXT NOT NULL,
    FOREIGN KEY (classification_run_id) REFERENCES classifications(run_id)
);
"""


def default_db_path() -> Path:
    configured = os.environ.get("BOX3_DB_PATH", "").strip()
    return Path(configured) if configured else Path(__file__).resolve().parent.parent / "box3_advisor.db"


def _connect(db_path: Path | None) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path or default_db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    # Databases from before businesses existed get the new columns. Rows are kept.
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(classifications)")}
    if "business_id" not in columns:
        conn.execute("ALTER TABLE classifications ADD COLUMN business_id TEXT")
    if "subject_kind" not in columns:
        conn.execute("ALTER TABLE classifications ADD COLUMN subject_kind TEXT NOT NULL DEFAULT 'technology'")
    conn.commit()
    return conn


def init_db(db_path: Path | None = None) -> None:
    with closing(_connect(db_path)) as conn:
        conn.commit()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def save_business(
    profile: BusinessProfile, business_id: str | None = None, db_path: Path | None = None
) -> str:
    """Adds a business, or updates it when given its id."""
    now = _now()
    with closing(_connect(db_path)) as conn, conn:
        if business_id:
            conn.execute(
                "UPDATE businesses SET updated_at = ?, name = ?, profile_json = ? WHERE business_id = ?",
                (now, profile.name, profile.model_dump_json(), business_id),
            )
        else:
            business_id = uuid.uuid4().hex
            conn.execute(
                "INSERT INTO businesses VALUES (?, ?, ?, ?, ?)",
                (business_id, now, now, profile.name, profile.model_dump_json()),
            )
    return business_id


def list_businesses(db_path: Path | None = None) -> list[dict]:
    with closing(_connect(db_path)) as conn:
        rows = conn.execute(
            "SELECT b.business_id, b.name, COUNT(c.run_id) AS runs FROM businesses b "
            "LEFT JOIN classifications c ON c.business_id = b.business_id "
            "GROUP BY b.business_id ORDER BY b.name COLLATE NOCASE"
        ).fetchall()
    return [dict(row) for row in rows]


def get_business(business_id: str, db_path: Path | None = None) -> BusinessProfile | None:
    with closing(_connect(db_path)) as conn:
        row = conn.execute(
            "SELECT profile_json FROM businesses WHERE business_id = ?", (business_id,)
        ).fetchone()
    return BusinessProfile.model_validate_json(row["profile_json"]) if row else None


def delete_business(business_id: str, db_path: Path | None = None) -> None:
    """Removes the profile. Its past analyses stay in History, without the link."""
    with closing(_connect(db_path)) as conn, conn:
        conn.execute("UPDATE classifications SET business_id = NULL WHERE business_id = ?", (business_id,))
        conn.execute("DELETE FROM businesses WHERE business_id = ?", (business_id,))


def save_classification(
    result: ClassificationResult,
    dossier_md: str = "",
    db_path: Path | None = None,
    business_id: str | None = None,
    subject_kind: str = "technology",
) -> str:
    run_id = uuid.uuid4().hex
    with closing(_connect(db_path)) as conn, conn:
        conn.execute(
            "INSERT INTO classifications "
            "(run_id, created_at, subject, result_json, dossier_md, business_id, subject_kind) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (run_id, _now(), result.subject, result.model_dump_json(), dossier_md, business_id, subject_kind),
        )
    return run_id


def save_system_review(
    result: SystemReviewResult, classification_run_id: str, db_path: Path | None = None
) -> str:
    run_id = uuid.uuid4().hex
    with closing(_connect(db_path)) as conn, conn:
        conn.execute(
            "INSERT INTO system_reviews VALUES (?, ?, ?, ?)",
            (run_id, classification_run_id, _now(), result.model_dump_json()),
        )
    return run_id


def save_roadmap(result: Roadmap, system_review_run_id: str, db_path: Path | None = None) -> str:
    run_id = uuid.uuid4().hex
    with closing(_connect(db_path)) as conn, conn:
        conn.execute(
            "INSERT INTO roadmaps VALUES (?, ?, ?, ?)",
            (run_id, system_review_run_id, _now(), result.model_dump_json()),
        )
    return run_id


def save_financial_model(
    result: FinancialModel, classification_run_id: str, db_path: Path | None = None
) -> str:
    run_id = uuid.uuid4().hex
    with closing(_connect(db_path)) as conn, conn:
        conn.execute(
            "INSERT INTO financial_models VALUES (?, ?, ?, ?)",
            (run_id, classification_run_id, _now(), result.model_dump_json()),
        )
    return run_id


def save_value_score(result: ValueScore, classification_run_id: str, db_path: Path | None = None) -> str:
    run_id = uuid.uuid4().hex
    with closing(_connect(db_path)) as conn, conn:
        conn.execute(
            "INSERT INTO value_scores VALUES (?, ?, ?, ?)",
            (run_id, classification_run_id, _now(), result.model_dump_json()),
        )
    return run_id


def save_deep_dive(checked: CheckedDeepDive, registry: EvidenceRegistry, classification_run_id: str,
                   db_path: Path | None = None) -> str:
    """Saves the report with its checker results and the evidence its citations point to."""
    run_id = uuid.uuid4().hex
    with closing(_connect(db_path)) as conn, conn:
        conn.execute(
            "INSERT INTO deep_dives VALUES (?, ?, ?, ?, ?, ?, ?)",
            (run_id, classification_run_id, _now(), checked.report.model_dump_json(),
             json.dumps(checked.check.to_dict()), json.dumps(registry.to_dict()), checked.rounds),
        )
    return run_id


def _deep_dive_from_row(row) -> dict | None:
    if row is None:
        return None
    return {
        "report": DeepDive.model_validate_json(row["report_json"]),
        "check": CheckResult.from_dict(json.loads(row["check_json"])),
        "evidence": EvidenceRegistry.from_dict(json.loads(row["evidence_json"])),
        "rounds": row["rounds"],
        "created_at": row["created_at"],
    }


def save_conversation(conversation, db_path: Path | None = None) -> None:
    """Saves an Advisor conversation (advisor.Conversation), creating or replacing it."""
    now = _now()
    with closing(_connect(db_path)) as conn, conn:
        conn.execute(
            "INSERT INTO conversations VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(conversation_id) DO UPDATE SET updated_at = excluded.updated_at, "
            "title = excluded.title, business_id = excluded.business_id, data_json = excluded.data_json",
            (conversation.conversation_id, now, now, conversation.title, conversation.business_id,
             conversation.to_json()),
        )


def list_conversations(db_path: Path | None = None, limit: int = 50) -> list[dict]:
    with closing(_connect(db_path)) as conn:
        rows = conn.execute(
            "SELECT c.conversation_id, c.created_at, c.updated_at, c.title, c.business_id, b.name AS business_name "
            "FROM conversations c LEFT JOIN businesses b ON b.business_id = c.business_id "
            "ORDER BY c.updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_conversation(conversation_id: str, db_path: Path | None = None):
    from .advisor import Conversation  # The advisor module imports this one.

    with closing(_connect(db_path)) as conn:
        row = conn.execute(
            "SELECT data_json FROM conversations WHERE conversation_id = ?", (conversation_id,)
        ).fetchone()
    return Conversation.from_json(row["data_json"]) if row else None


def delete_conversation(conversation_id: str, db_path: Path | None = None) -> None:
    with closing(_connect(db_path)) as conn, conn:
        conn.execute("DELETE FROM conversations WHERE conversation_id = ?", (conversation_id,))


def save_intelligence_report(checked, registry: EvidenceRegistry, task: dict, conversation_id: str | None = None,
                             db_path: Path | None = None) -> str:
    """Saves an investigation's report with its checker results, evidence and task state."""
    report = checked.report
    recs = report.recommendations.recommendations
    summary = "; ".join(f"{r.rank}. {r.title}" for r in recs[:3]) or "No major investment recommended"
    report_id = uuid.uuid4().hex
    with closing(_connect(db_path)) as conn, conn:
        conn.execute(
            "INSERT INTO intelligence_reports VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (report_id, conversation_id, _now(), report.brief.entity_name, summary, report.model_dump_json(),
             json.dumps(checked.check.to_dict()), json.dumps(registry.to_dict()), json.dumps(task), checked.rounds),
        )
    return report_id


def get_intelligence_report(report_id: str, db_path: Path | None = None) -> dict | None:
    from .intelligence_report import IntelligenceReport, ReportCheckResult

    with closing(_connect(db_path)) as conn:
        row = conn.execute("SELECT * FROM intelligence_reports WHERE report_id = ?", (report_id,)).fetchone()
    if row is None:
        return None
    return {
        "report_id": row["report_id"], "conversation_id": row["conversation_id"], "created_at": row["created_at"],
        "report": IntelligenceReport.model_validate_json(row["report_json"]),
        "check": ReportCheckResult.from_dict(json.loads(row["check_json"])),
        "evidence": EvidenceRegistry.from_dict(json.loads(row["evidence_json"])),
        "task": json.loads(row["task_json"]), "rounds": row["rounds"],
    }


def list_intelligence_reports(db_path: Path | None = None, name: str = "") -> list[dict]:
    with closing(_connect(db_path)) as conn:
        rows = conn.execute(
            "SELECT report_id, conversation_id, created_at, entity_name, summary FROM intelligence_reports "
            "WHERE ? = '' OR lower(entity_name) LIKE '%' || lower(?) || '%' ORDER BY created_at DESC",
            (name, name),
        ).fetchall()
    return [dict(r) for r in rows]


def _latest(conn: sqlite3.Connection, table: str, classification_run_id: str):
    return conn.execute(
        f"SELECT * FROM {table} WHERE classification_run_id = ? ORDER BY created_at DESC LIMIT 1",
        (classification_run_id,),
    ).fetchone()


def list_runs(db_path: Path | None = None, business_id: str | None = None) -> list[dict]:
    """Classifications, newest first, with whether later steps exist."""
    with closing(_connect(db_path)) as conn:
        rows = conn.execute(
            """
            SELECT c.run_id, c.created_at, c.subject, c.result_json, c.business_id, c.subject_kind,
                   b.name AS business_name,
                   (SELECT s.result_json FROM system_reviews s
                    WHERE s.classification_run_id = c.run_id
                    ORDER BY s.created_at DESC LIMIT 1) AS review_json,
                   EXISTS(SELECT 1 FROM system_reviews s
                          WHERE s.classification_run_id = c.run_id) AS has_review,
                   EXISTS(SELECT 1 FROM system_reviews s
                          JOIN roadmaps r ON r.system_review_run_id = s.run_id
                          WHERE s.classification_run_id = c.run_id) AS has_roadmap,
                   EXISTS(SELECT 1 FROM financial_models f
                          WHERE f.classification_run_id = c.run_id) AS has_financials
            FROM classifications c
            LEFT JOIN businesses b ON b.business_id = c.business_id
            WHERE ? IS NULL OR c.business_id = ?
            ORDER BY c.created_at DESC
            """,
            (business_id, business_id),
        ).fetchall()
    runs = []
    for row in rows:
        result = ClassificationResult.model_validate_json(row["result_json"])
        review = (
            SystemReviewResult.model_validate_json(row["review_json"]) if row["review_json"] else None
        )
        runs.append({
            "run_id": row["run_id"],
            "created_at": row["created_at"],
            "subject": row["subject"],
            "box": result.box,
            "confidence": result.confidence,
            "has_review": bool(row["has_review"]),
            "has_roadmap": bool(row["has_roadmap"]),
            "has_financials": bool(row["has_financials"]),
            "business_id": row["business_id"],
            "business_name": row["business_name"],
            "subject_kind": row["subject_kind"],
            "risk": review.risk if review else None,
            "profit_potential": review.profit_potential if review else None,
        })
    return runs


def get_run(classification_run_id: str, db_path: Path | None = None) -> dict | None:
    """A classification with its latest system review and roadmap, if any."""
    with closing(_connect(db_path)) as conn:
        row = conn.execute(
            "SELECT * FROM classifications WHERE run_id = ?", (classification_run_id,)
        ).fetchone()
        if row is None:
            return None
        review = conn.execute(
            "SELECT * FROM system_reviews WHERE classification_run_id = ? "
            "ORDER BY created_at DESC LIMIT 1",
            (classification_run_id,),
        ).fetchone()
        roadmap = None
        if review is not None:
            roadmap = conn.execute(
                "SELECT * FROM roadmaps WHERE system_review_run_id = ? "
                "ORDER BY created_at DESC LIMIT 1",
                (review["run_id"],),
            ).fetchone()
        financials = _latest(conn, "financial_models", classification_run_id)
        value_score = _latest(conn, "value_scores", classification_run_id)
        deep = _latest(conn, "deep_dives", classification_run_id)

    return {
        "run_id": row["run_id"],
        "created_at": row["created_at"],
        "dossier_md": row["dossier_md"],
        "business_id": row["business_id"],
        "subject_kind": row["subject_kind"],
        "classification": ClassificationResult.model_validate_json(row["result_json"]),
        "system_review_run_id": review["run_id"] if review else None,
        "system_review": (
            SystemReviewResult.model_validate_json(review["result_json"]) if review else None
        ),
        "roadmap": Roadmap.model_validate_json(roadmap["result_json"]) if roadmap else None,
        "financial_model": (
            FinancialModel.model_validate_json(financials["result_json"]) if financials else None
        ),
        "value_score": ValueScore.model_validate_json(value_score["result_json"]) if value_score else None,
        "deep_dive": _deep_dive_from_row(deep),
    }
