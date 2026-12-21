"""SQLite storage for the Governance, Risk & Compliance Platform.

Defensive, offline record-keeping for YOUR OWN organisation: compliance
frameworks and controls, policies, audits, evidence records and a risk
register, all typed in by the owner (or the clearly-labelled DEMO data).
The platform never scans, probes or contacts any system; there is no
network code in this project at all.
"""
import os
import sqlite3
from datetime import datetime, timezone

DEFAULT_DB = os.environ.get(
    "GRC_DB",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "grc.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS frameworks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    version TEXT DEFAULT '',
    description TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active',
    owner TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS controls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    framework_id INTEGER NOT NULL REFERENCES frameworks(id) ON DELETE CASCADE,
    code TEXT NOT NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'general',
    description TEXT DEFAULT '',
    implementation_status TEXT NOT NULL DEFAULT 'not_started',
    maturity INTEGER NOT NULL DEFAULT 0,
    priority TEXT NOT NULL DEFAULT 'medium',
    owner TEXT DEFAULT '',
    test_frequency TEXT NOT NULL DEFAULT 'annual',
    last_tested_date TEXT DEFAULT '',
    next_review_date TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(framework_id, code)
);
CREATE TABLE IF NOT EXISTS policies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL DEFAULT 'general',
    status TEXT NOT NULL DEFAULT 'draft',
    version TEXT NOT NULL DEFAULT '1.0',
    owner TEXT DEFAULT '',
    effective_date TEXT DEFAULT '',
    review_date TEXT DEFAULT '',
    summary TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    framework_id INTEGER REFERENCES frameworks(id) ON DELETE SET NULL,
    audit_type TEXT NOT NULL DEFAULT 'internal',
    status TEXT NOT NULL DEFAULT 'planned',
    auditor TEXT DEFAULT '',
    start_date TEXT DEFAULT '',
    end_date TEXT DEFAULT '',
    scope TEXT DEFAULT '',
    conclusion TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS assessments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    audit_id INTEGER NOT NULL REFERENCES audits(id) ON DELETE CASCADE,
    control_id INTEGER NOT NULL REFERENCES controls(id) ON DELETE CASCADE,
    result TEXT NOT NULL DEFAULT 'not_tested',
    notes TEXT DEFAULT '',
    assessor TEXT DEFAULT '',
    assessed_date TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(audit_id, control_id)
);
CREATE TABLE IF NOT EXISTS evidence (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    control_id INTEGER REFERENCES controls(id) ON DELETE CASCADE,
    audit_id INTEGER REFERENCES audits(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    evidence_type TEXT NOT NULL DEFAULT 'document',
    reference TEXT DEFAULT '',
    collected_date TEXT DEFAULT '',
    expiry_date TEXT DEFAULT '',
    owner TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'current',
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS risks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL DEFAULT 'operational',
    description TEXT DEFAULT '',
    likelihood INTEGER NOT NULL DEFAULT 3,
    impact INTEGER NOT NULL DEFAULT 3,
    residual_likelihood INTEGER NOT NULL DEFAULT 2,
    residual_impact INTEGER NOT NULL DEFAULT 2,
    status TEXT NOT NULL DEFAULT 'open',
    treatment TEXT NOT NULL DEFAULT 'mitigate',
    owner TEXT DEFAULT '',
    review_date TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS control_risks (
    control_id INTEGER NOT NULL REFERENCES controls(id) ON DELETE CASCADE,
    risk_id INTEGER NOT NULL REFERENCES risks(id) ON DELETE CASCADE,
    effectiveness TEXT NOT NULL DEFAULT 'medium',
    PRIMARY KEY (control_id, risk_id)
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    detail TEXT DEFAULT '',
    source_type TEXT NOT NULL DEFAULT 'manual',
    source_id INTEGER,
    priority TEXT NOT NULL DEFAULT 'medium',
    status TEXT NOT NULL DEFAULT 'open',
    assignee TEXT DEFAULT '',
    due_date TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    closed_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT DEFAULT ''
);
"""

TABLES = ("tasks", "control_risks", "evidence", "assessments", "audits",
          "risks", "policies", "controls", "frameworks", "audit_log")


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_db(path=None):
    conn = sqlite3.connect(path or DEFAULT_DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def audit(conn, action, detail=""):
    conn.execute("INSERT INTO audit_log(ts, action, detail) VALUES (?,?,?)",
                 (now_iso(), action, detail))
    conn.commit()


def recent_audit(conn, limit=50):
    return conn.execute(
        "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?",
        (int(limit),)).fetchall()


def clear_all(conn):
    for table in TABLES:
        conn.execute(f"DELETE FROM {table}")
    conn.commit()


def is_empty(conn):
    row = conn.execute("SELECT COUNT(*) AS n FROM frameworks").fetchone()
    return row["n"] == 0
