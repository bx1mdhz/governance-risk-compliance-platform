"""Policies, audits/assessments and evidence records (own organisation)."""
import sqlite3

import db as dbmod
from validation import choice, req, valid_date

POLICY_STATUSES = ("draft", "in_review", "approved", "published", "retired")
POLICY_CATEGORIES = ("security", "privacy", "hr", "operations", "acceptable_use",
                     "incident_response", "data", "general")
POLICY_TRANSITIONS = {
    "draft": ("in_review", "retired"),
    "in_review": ("approved", "draft"),
    "approved": ("published", "in_review"),
    "published": ("in_review", "retired"),
    "retired": ("draft",),
}

AUDIT_TYPES = ("internal", "external", "self_assessment")
AUDIT_STATUSES = ("planned", "in_progress", "completed", "cancelled")
AUDIT_TRANSITIONS = {
    "planned": ("in_progress", "cancelled"),
    "in_progress": ("completed", "cancelled"),
    "completed": (),
    "cancelled": ("planned",),
}

ASSESSMENT_RESULTS = ("compliant", "partial", "non_compliant", "not_tested")
EVIDENCE_TYPES = ("document", "screenshot", "log", "report", "ticket",
                  "configuration", "other")
EVIDENCE_STATUSES = ("current", "superseded", "archived")


# --- policies ----------------------------------------------------------------

def create_policy(conn, title, category="general", status="draft",
                  version="1.0", owner="", effective_date="",
                  review_date="", summary=""):
    title = req(title, "title")
    choice(category, POLICY_CATEGORIES, "category")
    choice(status, POLICY_STATUSES, "status")
    version = req(version, "version")
    effective_date = valid_date(effective_date, "effective_date")
    review_date = valid_date(review_date, "review_date")
    if effective_date and review_date and review_date < effective_date:
        raise ValueError("review_date cannot be before effective_date")
    now = dbmod.now_iso()
    try:
        cur = conn.execute(
            "INSERT INTO policies(title,category,status,version,owner,"
            "effective_date,review_date,summary,created_at,updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (title, category, status, version, owner.strip(),
             effective_date, review_date, summary.strip(), now, now))
        conn.commit()
    except sqlite3.IntegrityError:
        raise ValueError(f"policy title already exists: {title}")
    dbmod.audit(conn, "policy.create", title)
    return cur.lastrowid


def get_policy(conn, policy_id):
    return conn.execute("SELECT * FROM policies WHERE id=?",
                        (policy_id,)).fetchone()


def list_policies(conn, status=None, category=None):
    sql = "SELECT * FROM policies WHERE 1=1"
    params = []
    if status:
        choice(status, POLICY_STATUSES, "status")
        sql += " AND status=?"
        params.append(status)
    if category:
        choice(category, POLICY_CATEGORIES, "category")
        sql += " AND category=?"
        params.append(category)
    return conn.execute(sql + " ORDER BY title", params).fetchall()


def set_policy_status(conn, policy_id, new_status, today=""):
    pol = get_policy(conn, policy_id)
    if pol is None:
        raise ValueError("policy not found")
    choice(new_status, POLICY_STATUSES, "status")
    current = pol["status"]
    if new_status == current:
        return policy_id
    if new_status not in POLICY_TRANSITIONS[current]:
        raise ValueError(f"cannot move policy from {current} to {new_status}")
    effective = pol["effective_date"]
    if new_status == "published" and today and not effective:
        effective = valid_date(today, "today")
    conn.execute(
        "UPDATE policies SET status=?, effective_date=?, updated_at=? "
        "WHERE id=?", (new_status, effective, dbmod.now_iso(), policy_id))
    conn.commit()
    dbmod.audit(conn, "policy.status",
                f"{pol['title']}: {current} -> {new_status}")
    return policy_id


def update_policy(conn, policy_id, **fields):
    pol = get_policy(conn, policy_id)
    if pol is None:
        raise ValueError("policy not found")
    allowed = {"category", "version", "owner", "effective_date",
               "review_date", "summary"}
    unknown = set(fields) - allowed
    if unknown:
        raise ValueError(f"unknown field(s): {', '.join(sorted(unknown))}")
    if "category" in fields:
        choice(fields["category"], POLICY_CATEGORIES, "category")
    if "version" in fields:
        fields["version"] = req(fields["version"], "version")
    for f in ("effective_date", "review_date"):
        if f in fields:
            fields[f] = valid_date(fields[f], f)
    if not fields:
        return policy_id
    sets = ", ".join(f"{k}=?" for k in fields)
    conn.execute(f"UPDATE policies SET {sets}, updated_at=? WHERE id=?",
                 (*fields.values(), dbmod.now_iso(), policy_id))
    conn.commit()
    dbmod.audit(conn, "policy.update", pol["title"])
    return policy_id


def delete_policy(conn, policy_id):
    pol = get_policy(conn, policy_id)
    if pol is None:
        raise ValueError("policy not found")
    conn.execute("DELETE FROM policies WHERE id=?", (policy_id,))
    conn.commit()
    dbmod.audit(conn, "policy.delete", pol["title"])


def policies_overdue_for_review(conn, today):
    valid_date(today, "today")
    return conn.execute(
        "SELECT * FROM policies WHERE review_date != '' AND review_date < ? "
        "AND status IN ('published','approved') ORDER BY review_date",
        (today,)).fetchall()


def policies_due_soon(conn, today, within_days=30):
    from datetime import date, timedelta
    valid_date(today, "today")
    end = (date.fromisoformat(today) + timedelta(days=within_days)).isoformat()
    return conn.execute(
        "SELECT * FROM policies WHERE review_date BETWEEN ? AND ? "
        "AND status IN ('published','approved') ORDER BY review_date",
        (today, end)).fetchall()


# --- audits & assessments ------------------------------------------------------

def create_audit(conn, title, framework_id=None, audit_type="internal",
                 status="planned", auditor="", start_date="", end_date="",
                 scope="", conclusion=""):
    title = req(title, "title")
    choice(audit_type, AUDIT_TYPES, "audit_type")
    choice(status, AUDIT_STATUSES, "status")
    if framework_id is not None:
        fw = conn.execute("SELECT id FROM frameworks WHERE id=?",
                          (framework_id,)).fetchone()
        if fw is None:
            raise ValueError("framework not found")
    start_date = valid_date(start_date, "start_date")
    end_date = valid_date(end_date, "end_date")
    if start_date and end_date and end_date < start_date:
        raise ValueError("end_date cannot be before start_date")
    now = dbmod.now_iso()
    cur = conn.execute(
        "INSERT INTO audits(title,framework_id,audit_type,status,auditor,"
        "start_date,end_date,scope,conclusion,created_at,updated_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (title, framework_id, audit_type, status, auditor.strip(),
         start_date, end_date, scope.strip(), conclusion.strip(), now, now))
    conn.commit()
    dbmod.audit(conn, "audit.create", title)
    return cur.lastrowid


def get_audit(conn, audit_id):
    return conn.execute(
        "SELECT a.*, f.code AS framework_code FROM audits a "
        "LEFT JOIN frameworks f ON f.id=a.framework_id WHERE a.id=?",
        (audit_id,)).fetchone()


def list_audits(conn, status=None, audit_type=None):
    sql = ("SELECT a.*, f.code AS framework_code FROM audits a "
           "LEFT JOIN frameworks f ON f.id=a.framework_id WHERE 1=1")
    params = []
    if status:
        choice(status, AUDIT_STATUSES, "status")
        sql += " AND a.status=?"
        params.append(status)
    if audit_type:
        choice(audit_type, AUDIT_TYPES, "audit_type")
        sql += " AND a.audit_type=?"
        params.append(audit_type)
    return conn.execute(sql + " ORDER BY a.id DESC", params).fetchall()


def set_audit_status(conn, audit_id, new_status, today="",
                     conclusion=None):
    aud = get_audit(conn, audit_id)
    if aud is None:
        raise ValueError("audit not found")
    choice(new_status, AUDIT_STATUSES, "status")
    current = aud["status"]
    if new_status == current:
        return audit_id
    if new_status not in AUDIT_TRANSITIONS[current]:
        raise ValueError(f"cannot move audit from {current} to {new_status}")
    start, end = aud["start_date"], aud["end_date"]
    if new_status == "in_progress" and today and not start:
        start = valid_date(today, "today")
    if new_status == "completed" and today and not end:
        end = valid_date(today, "today")
    conn.execute(
        "UPDATE audits SET status=?, start_date=?, end_date=?, "
        "conclusion=?, updated_at=? WHERE id=?",
        (new_status, start, end,
         aud["conclusion"] if conclusion is None else conclusion.strip(),
         dbmod.now_iso(), audit_id))
    conn.commit()
    dbmod.audit(conn, "audit.status",
                f"{aud['title']}: {current} -> {new_status}")
    return audit_id


def delete_audit(conn, audit_id):
    aud = get_audit(conn, audit_id)
    if aud is None:
        raise ValueError("audit not found")
    conn.execute("DELETE FROM audits WHERE id=?", (audit_id,))
    conn.commit()
    dbmod.audit(conn, "audit.delete", aud["title"])


def record_assessment(conn, audit_id, control_id, result="not_tested",
                      notes="", assessor="", assessed_date=""):
    """Insert or update the assessment of one control in one audit."""
    if get_audit(conn, audit_id) is None:
        raise ValueError("audit not found")
    ctl = conn.execute("SELECT id, code FROM controls WHERE id=?",
                       (control_id,)).fetchone()
    if ctl is None:
        raise ValueError("control not found")
    choice(result, ASSESSMENT_RESULTS, "result")
    assessed_date = valid_date(assessed_date, "assessed_date")
    now = dbmod.now_iso()
    conn.execute(
        "INSERT INTO assessments(audit_id,control_id,result,notes,assessor,"
        "assessed_date,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?) "
        "ON CONFLICT(audit_id,control_id) DO UPDATE SET result=excluded.result,"
        "notes=excluded.notes,assessor=excluded.assessor,"
        "assessed_date=excluded.assessed_date,updated_at=excluded.updated_at",
        (audit_id, control_id, result, notes.strip(), assessor.strip(),
         assessed_date, now, now))
    conn.commit()
    dbmod.audit(conn, "assessment.record", f"{ctl['code']}: {result}")
    row = conn.execute(
        "SELECT id FROM assessments WHERE audit_id=? AND control_id=?",
        (audit_id, control_id)).fetchone()
    return row["id"]


def list_assessments(conn, audit_id=None, result=None):
    sql = ("SELECT s.*, c.code AS control_code, c.title AS control_title, "
           "a.title AS audit_title FROM assessments s "
           "JOIN controls c ON c.id=s.control_id "
           "JOIN audits a ON a.id=s.audit_id WHERE 1=1")
    params = []
    if audit_id is not None:
        sql += " AND s.audit_id=?"
        params.append(audit_id)
    if result:
        choice(result, ASSESSMENT_RESULTS, "result")
        sql += " AND s.result=?"
        params.append(result)
    return conn.execute(sql + " ORDER BY c.code", params).fetchall()


def assessment_summary(conn, audit_id):
    rows = conn.execute(
        "SELECT result, COUNT(*) AS n FROM assessments WHERE audit_id=? "
        "GROUP BY result", (audit_id,)).fetchall()
    summary = {r: 0 for r in ASSESSMENT_RESULTS}
    for row in rows:
        summary[row["result"]] = row["n"]
    tested = summary["compliant"] + summary["partial"] + \
        summary["non_compliant"]
    summary["tested"] = tested
    summary["total"] = tested + summary["not_tested"]
    summary["pass_rate"] = (
        round(100.0 * (summary["compliant"] + 0.5 * summary["partial"])
              / tested, 1) if tested else None)
    return summary


# --- evidence ------------------------------------------------------------------

def create_evidence(conn, title, control_id=None, audit_id=None,
                    evidence_type="document", reference="",
                    collected_date="", expiry_date="", owner="",
                    status="current", notes=""):
    title = req(title, "title")
    choice(evidence_type, EVIDENCE_TYPES, "evidence_type")
    choice(status, EVIDENCE_STATUSES, "status")
    if control_id is not None and conn.execute(
            "SELECT id FROM controls WHERE id=?",
            (control_id,)).fetchone() is None:
        raise ValueError("control not found")
    if audit_id is not None and get_audit(conn, audit_id) is None:
        raise ValueError("audit not found")
    collected_date = valid_date(collected_date, "collected_date")
    expiry_date = valid_date(expiry_date, "expiry_date")
    if collected_date and expiry_date and expiry_date < collected_date:
        raise ValueError("expiry_date cannot be before collected_date")
    now = dbmod.now_iso()
    cur = conn.execute(
        "INSERT INTO evidence(control_id,audit_id,title,evidence_type,"
        "reference,collected_date,expiry_date,owner,status,notes,"
        "created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (control_id, audit_id, title, evidence_type, reference.strip(),
         collected_date, expiry_date, owner.strip(), status, notes.strip(),
         now, now))
    conn.commit()
    dbmod.audit(conn, "evidence.create", title)
    return cur.lastrowid


def get_evidence(conn, evidence_id):
    return conn.execute(
        "SELECT e.*, c.code AS control_code FROM evidence e "
        "LEFT JOIN controls c ON c.id=e.control_id WHERE e.id=?",
        (evidence_id,)).fetchone()


def list_evidence(conn, control_id=None, status=None):
    sql = ("SELECT e.*, c.code AS control_code FROM evidence e "
           "LEFT JOIN controls c ON c.id=e.control_id WHERE 1=1")
    params = []
    if control_id is not None:
        sql += " AND e.control_id=?"
        params.append(control_id)
    if status:
        choice(status, EVIDENCE_STATUSES, "status")
        sql += " AND e.status=?"
        params.append(status)
    return conn.execute(sql + " ORDER BY e.id DESC", params).fetchall()


def set_evidence_status(conn, evidence_id, new_status):
    ev = get_evidence(conn, evidence_id)
    if ev is None:
        raise ValueError("evidence not found")
    choice(new_status, EVIDENCE_STATUSES, "status")
    conn.execute("UPDATE evidence SET status=?, updated_at=? WHERE id=?",
                 (new_status, dbmod.now_iso(), evidence_id))
    conn.commit()
    dbmod.audit(conn, "evidence.status", f"{ev['title']}: {new_status}")
    return evidence_id


def delete_evidence(conn, evidence_id):
    ev = get_evidence(conn, evidence_id)
    if ev is None:
        raise ValueError("evidence not found")
    conn.execute("DELETE FROM evidence WHERE id=?", (evidence_id,))
    conn.commit()
    dbmod.audit(conn, "evidence.delete", ev["title"])


def evidence_state(row, today):
    """current / expiring_soon (<=30d) / expired / superseded / archived."""
    if row["status"] != "current":
        return row["status"]
    expiry = row["expiry_date"]
    if not expiry:
        return "current"
    from datetime import date, timedelta
    if expiry < today:
        return "expired"
    soon = (date.fromisoformat(today) + timedelta(days=30)).isoformat()
    return "expiring_soon" if expiry <= soon else "current"


def expired_evidence(conn, today):
    valid_date(today, "today")
    return [r for r in list_evidence(conn, status="current")
            if evidence_state(r, today) == "expired"]


def expiring_evidence(conn, today, within_days=30):
    from datetime import date, timedelta
    valid_date(today, "today")
    end = (date.fromisoformat(today) + timedelta(days=within_days)).isoformat()
    return conn.execute(
        "SELECT e.*, c.code AS control_code FROM evidence e "
        "LEFT JOIN controls c ON c.id=e.control_id "
        "WHERE e.status='current' AND e.expiry_date BETWEEN ? AND ? "
        "ORDER BY e.expiry_date", (today, end)).fetchall()
