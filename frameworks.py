"""Compliance frameworks and controls for your own organisation."""
import sqlite3

import db as dbmod
from validation import PRIORITIES, choice, int_range, req, valid_date

FRAMEWORK_STATUSES = ("active", "archived")
CONTROL_STATUSES = ("not_started", "in_progress", "partially_implemented",
                    "implemented", "not_applicable")
CONTROL_CATEGORIES = ("governance", "access_control", "asset_management",
                      "operations", "incident_response", "privacy",
                      "physical", "supplier", "cryptography", "general")
TEST_FREQUENCIES = ("monthly", "quarterly", "semi_annual", "annual",
                    "continuous")

# Allowed control implementation transitions (workflow rules live here so
# every caller — web, CLI, tests — shares one state machine).
CONTROL_TRANSITIONS = {
    "not_started": ("in_progress", "not_applicable"),
    "in_progress": ("partially_implemented", "implemented", "not_started",
                    "not_applicable"),
    "partially_implemented": ("implemented", "in_progress",
                              "not_applicable"),
    "implemented": ("partially_implemented", "in_progress"),
    "not_applicable": ("not_started", "in_progress"),
}


# --- frameworks --------------------------------------------------------------

def create_framework(conn, code, name, version="", description="",
                     status="active", owner=""):
    code = req(code, "code").upper()
    name = req(name, "name")
    choice(status, FRAMEWORK_STATUSES, "status")
    now = dbmod.now_iso()
    try:
        cur = conn.execute(
            "INSERT INTO frameworks(code,name,version,description,status,"
            "owner,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?)",
            (code, name, version.strip(), description.strip(), status,
             owner.strip(), now, now))
        conn.commit()
    except sqlite3.IntegrityError:
        raise ValueError(f"framework code already exists: {code}")
    dbmod.audit(conn, "framework.create", code)
    return cur.lastrowid


def get_framework(conn, framework_id):
    return conn.execute("SELECT * FROM frameworks WHERE id=?",
                        (framework_id,)).fetchone()


def get_framework_by_code(conn, code):
    return conn.execute("SELECT * FROM frameworks WHERE code=?",
                        ((code or "").strip().upper(),)).fetchone()


def list_frameworks(conn, status=None):
    sql = "SELECT * FROM frameworks"
    params = []
    if status:
        choice(status, FRAMEWORK_STATUSES, "status")
        sql += " WHERE status=?"
        params.append(status)
    return conn.execute(sql + " ORDER BY code", params).fetchall()


def update_framework(conn, framework_id, **fields):
    fw = get_framework(conn, framework_id)
    if fw is None:
        raise ValueError("framework not found")
    allowed = {"name", "version", "description", "status", "owner"}
    unknown = set(fields) - allowed
    if unknown:
        raise ValueError(f"unknown field(s): {', '.join(sorted(unknown))}")
    if "status" in fields:
        choice(fields["status"], FRAMEWORK_STATUSES, "status")
    if "name" in fields:
        fields["name"] = req(fields["name"], "name")
    if not fields:
        return framework_id
    sets = ", ".join(f"{k}=?" for k in fields)
    conn.execute(f"UPDATE frameworks SET {sets}, updated_at=? WHERE id=?",
                 (*fields.values(), dbmod.now_iso(), framework_id))
    conn.commit()
    dbmod.audit(conn, "framework.update", fw["code"])
    return framework_id


def delete_framework(conn, framework_id):
    fw = get_framework(conn, framework_id)
    if fw is None:
        raise ValueError("framework not found")
    conn.execute("DELETE FROM frameworks WHERE id=?", (framework_id,))
    conn.commit()
    dbmod.audit(conn, "framework.delete", fw["code"])


# --- controls ----------------------------------------------------------------

def create_control(conn, framework_id, code, title, category="general",
                   description="", implementation_status="not_started",
                   maturity=0, priority="medium", owner="",
                   test_frequency="annual", last_tested_date="",
                   next_review_date="", notes=""):
    if get_framework(conn, framework_id) is None:
        raise ValueError("framework not found")
    code = req(code, "code")
    title = req(title, "title")
    choice(category, CONTROL_CATEGORIES, "category")
    choice(implementation_status, CONTROL_STATUSES, "implementation_status")
    choice(priority, PRIORITIES, "priority")
    choice(test_frequency, TEST_FREQUENCIES, "test_frequency")
    maturity = int_range(maturity, 0, 5, "maturity")
    last_tested_date = valid_date(last_tested_date, "last_tested_date")
    next_review_date = valid_date(next_review_date, "next_review_date")
    now = dbmod.now_iso()
    try:
        cur = conn.execute(
            "INSERT INTO controls(framework_id,code,title,category,"
            "description,implementation_status,maturity,priority,owner,"
            "test_frequency,last_tested_date,next_review_date,notes,"
            "created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (framework_id, code, title, category, description.strip(),
             implementation_status, maturity, priority, owner.strip(),
             test_frequency, last_tested_date, next_review_date,
             notes.strip(), now, now))
        conn.commit()
    except sqlite3.IntegrityError:
        raise ValueError(
            f"control code already exists in this framework: {code}")
    dbmod.audit(conn, "control.create", code)
    return cur.lastrowid


def get_control(conn, control_id):
    return conn.execute(
        "SELECT c.*, f.code AS framework_code, f.name AS framework_name "
        "FROM controls c JOIN frameworks f ON f.id=c.framework_id "
        "WHERE c.id=?", (control_id,)).fetchone()


def list_controls(conn, framework_id=None, status=None, category=None,
                  priority=None, owner=None, search=None):
    sql = ("SELECT c.*, f.code AS framework_code FROM controls c "
           "JOIN frameworks f ON f.id=c.framework_id WHERE 1=1")
    params = []
    if framework_id is not None:
        sql += " AND c.framework_id=?"
        params.append(framework_id)
    if status:
        choice(status, CONTROL_STATUSES, "status")
        sql += " AND c.implementation_status=?"
        params.append(status)
    if category:
        choice(category, CONTROL_CATEGORIES, "category")
        sql += " AND c.category=?"
        params.append(category)
    if priority:
        choice(priority, PRIORITIES, "priority")
        sql += " AND c.priority=?"
        params.append(priority)
    if owner:
        sql += " AND c.owner=?"
        params.append(owner)
    if search:
        sql += " AND (c.title LIKE ? OR c.code LIKE ?)"
        params += [f"%{search}%", f"%{search}%"]
    return conn.execute(
        sql + " ORDER BY f.code, c.code", params).fetchall()


def update_control(conn, control_id, **fields):
    ctl = get_control(conn, control_id)
    if ctl is None:
        raise ValueError("control not found")
    allowed = {"title", "category", "description", "maturity", "priority",
               "owner", "test_frequency", "last_tested_date",
               "next_review_date", "notes"}
    unknown = set(fields) - allowed
    if unknown:
        raise ValueError(f"unknown field(s): {', '.join(sorted(unknown))}")
    if "title" in fields:
        fields["title"] = req(fields["title"], "title")
    if "category" in fields:
        choice(fields["category"], CONTROL_CATEGORIES, "category")
    if "priority" in fields:
        choice(fields["priority"], PRIORITIES, "priority")
    if "test_frequency" in fields:
        choice(fields["test_frequency"], TEST_FREQUENCIES, "test_frequency")
    if "maturity" in fields:
        fields["maturity"] = int_range(fields["maturity"], 0, 5, "maturity")
    for f in ("last_tested_date", "next_review_date"):
        if f in fields:
            fields[f] = valid_date(fields[f], f)
    if not fields:
        return control_id
    sets = ", ".join(f"{k}=?" for k in fields)
    conn.execute(f"UPDATE controls SET {sets}, updated_at=? WHERE id=?",
                 (*fields.values(), dbmod.now_iso(), control_id))
    conn.commit()
    dbmod.audit(conn, "control.update", ctl["code"])
    return control_id


def set_control_status(conn, control_id, new_status, today=""):
    """Move a control through the implementation state machine."""
    ctl = get_control(conn, control_id)
    if ctl is None:
        raise ValueError("control not found")
    choice(new_status, CONTROL_STATUSES, "implementation_status")
    current = ctl["implementation_status"]
    if new_status == current:
        return control_id
    if new_status not in CONTROL_TRANSITIONS[current]:
        raise ValueError(
            f"cannot move control from {current} to {new_status}")
    last_tested = ctl["last_tested_date"]
    if new_status == "implemented" and today:
        last_tested = valid_date(today, "today")
    conn.execute(
        "UPDATE controls SET implementation_status=?, last_tested_date=?, "
        "updated_at=? WHERE id=?",
        (new_status, last_tested, dbmod.now_iso(), control_id))
    conn.commit()
    dbmod.audit(conn, "control.status",
                f"{ctl['code']}: {current} -> {new_status}")
    return control_id


def delete_control(conn, control_id):
    ctl = get_control(conn, control_id)
    if ctl is None:
        raise ValueError("control not found")
    conn.execute("DELETE FROM controls WHERE id=?", (control_id,))
    conn.commit()
    dbmod.audit(conn, "control.delete", ctl["code"])


def controls_due_for_review(conn, today):
    """Controls whose next review date has passed (excl. not_applicable)."""
    valid_date(today, "today")
    return conn.execute(
        "SELECT c.*, f.code AS framework_code FROM controls c "
        "JOIN frameworks f ON f.id=c.framework_id "
        "WHERE c.next_review_date != '' AND c.next_review_date < ? "
        "AND c.implementation_status != 'not_applicable' "
        "ORDER BY c.next_review_date", (today,)).fetchall()


def unowned_controls(conn):
    return conn.execute(
        "SELECT c.*, f.code AS framework_code FROM controls c "
        "JOIN frameworks f ON f.id=c.framework_id "
        "WHERE c.owner='' AND c.implementation_status != 'not_applicable' "
        "ORDER BY f.code, c.code").fetchall()


def controls_without_evidence(conn):
    return conn.execute(
        "SELECT c.*, f.code AS framework_code FROM controls c "
        "JOIN frameworks f ON f.id=c.framework_id "
        "LEFT JOIN evidence e ON e.control_id=c.id AND e.status='current' "
        "WHERE e.id IS NULL "
        "AND c.implementation_status IN ('implemented',"
        "'partially_implemented') ORDER BY f.code, c.code").fetchall()
