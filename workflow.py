"""Remediation tasks and gap-driven task generation (own organisation)."""
from datetime import date, timedelta

import db as dbmod
import frameworks as fw
import policies as pol
import risks as rsk
from validation import PRIORITIES, choice, req, valid_date

TASK_STATUSES = ("open", "in_progress", "done", "cancelled")
TASK_SOURCES = ("manual", "control", "risk", "audit", "policy", "evidence")
TASK_TRANSITIONS = {
    "open": ("in_progress", "done", "cancelled"),
    "in_progress": ("done", "cancelled", "open"),
    "done": ("open",),
    "cancelled": ("open",),
}
# Days allowed to remediate, by priority.
DUE_DAYS = {"critical": 7, "high": 30, "medium": 60, "low": 90}
OPEN_TASK_STATUSES = ("open", "in_progress")


def create_task(conn, title, detail="", source_type="manual", source_id=None,
                priority="medium", status="open", assignee="", due_date=""):
    title = req(title, "title")
    choice(source_type, TASK_SOURCES, "source_type")
    choice(priority, PRIORITIES, "priority")
    choice(status, TASK_STATUSES, "status")
    due_date = valid_date(due_date, "due_date")
    now = dbmod.now_iso()
    cur = conn.execute(
        "INSERT INTO tasks(title,detail,source_type,source_id,priority,"
        "status,assignee,due_date,created_at,updated_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)",
        (title, detail.strip(), source_type, source_id, priority, status,
         assignee.strip(), due_date, now, now))
    conn.commit()
    dbmod.audit(conn, "task.create", title)
    return cur.lastrowid


def get_task(conn, task_id):
    return conn.execute("SELECT * FROM tasks WHERE id=?",
                        (task_id,)).fetchone()


def list_tasks(conn, status=None, priority=None, assignee=None,
               open_only=False, source_type=None):
    sql = "SELECT * FROM tasks WHERE 1=1"
    params = []
    if status:
        choice(status, TASK_STATUSES, "status")
        sql += " AND status=?"
        params.append(status)
    if priority:
        choice(priority, PRIORITIES, "priority")
        sql += " AND priority=?"
        params.append(priority)
    if assignee:
        sql += " AND assignee=?"
        params.append(assignee)
    if source_type:
        choice(source_type, TASK_SOURCES, "source_type")
        sql += " AND source_type=?"
        params.append(source_type)
    if open_only:
        sql += " AND status IN ('open','in_progress')"
    order = ("CASE priority WHEN 'critical' THEN 0 WHEN 'high' THEN 1 "
             "WHEN 'medium' THEN 2 ELSE 3 END, due_date, id")
    return conn.execute(sql + f" ORDER BY {order}", params).fetchall()


def set_task_status(conn, task_id, new_status, today=""):
    task = get_task(conn, task_id)
    if task is None:
        raise ValueError("task not found")
    choice(new_status, TASK_STATUSES, "status")
    current = task["status"]
    if new_status == current:
        return task_id
    if new_status not in TASK_TRANSITIONS[current]:
        raise ValueError(f"cannot move task from {current} to {new_status}")
    closed_at = task["closed_at"]
    if new_status in ("done", "cancelled"):
        closed_at = valid_date(today, "today") if today else dbmod.now_iso()
    elif new_status == "open":
        closed_at = ""
    conn.execute(
        "UPDATE tasks SET status=?, closed_at=?, updated_at=? WHERE id=?",
        (new_status, closed_at, dbmod.now_iso(), task_id))
    conn.commit()
    dbmod.audit(conn, "task.status",
                f"{task['title']}: {current} -> {new_status}")
    return task_id


def update_task(conn, task_id, **fields):
    task = get_task(conn, task_id)
    if task is None:
        raise ValueError("task not found")
    allowed = {"title", "detail", "priority", "assignee", "due_date"}
    unknown = set(fields) - allowed
    if unknown:
        raise ValueError(f"unknown field(s): {', '.join(sorted(unknown))}")
    if "title" in fields:
        fields["title"] = req(fields["title"], "title")
    if "priority" in fields:
        choice(fields["priority"], PRIORITIES, "priority")
    if "due_date" in fields:
        fields["due_date"] = valid_date(fields["due_date"], "due_date")
    if not fields:
        return task_id
    sets = ", ".join(f"{k}=?" for k in fields)
    conn.execute(f"UPDATE tasks SET {sets}, updated_at=? WHERE id=?",
                 (*fields.values(), dbmod.now_iso(), task_id))
    conn.commit()
    dbmod.audit(conn, "task.update", task["title"])
    return task_id


def delete_task(conn, task_id):
    task = get_task(conn, task_id)
    if task is None:
        raise ValueError("task not found")
    conn.execute("DELETE FROM tasks WHERE id=?", (task_id,))
    conn.commit()
    dbmod.audit(conn, "task.delete", task["title"])


def is_overdue(task, today):
    return (task["status"] in OPEN_TASK_STATUSES
            and bool(task["due_date"]) and task["due_date"] < today)


def overdue_tasks(conn, today):
    valid_date(today, "today")
    return [t for t in list_tasks(conn, open_only=True)
            if is_overdue(t, today)]


def tasks_due_soon(conn, today, within_days=7):
    valid_date(today, "today")
    end = (date.fromisoformat(today) + timedelta(days=within_days)).isoformat()
    return [t for t in list_tasks(conn, open_only=True)
            if t["due_date"] and today <= t["due_date"] <= end]


def _due(today, priority):
    return (date.fromisoformat(today)
            + timedelta(days=DUE_DAYS[priority])).isoformat()


def _open_task_exists(conn, source_type, source_id, title):
    row = conn.execute(
        "SELECT id FROM tasks WHERE source_type=? AND source_id IS ? "
        "AND title=? AND status IN ('open','in_progress')",
        (source_type, source_id, title)).fetchone()
    return row is not None


def generate_tasks(conn, today):
    """Create remediation tasks for current gaps. Idempotent: a gap that
    already has an open task with the same title/source is skipped.
    Returns the list of newly created task ids."""
    valid_date(today, "today")
    created = []

    def add(title, detail, source_type, source_id, priority, assignee=""):
        if _open_task_exists(conn, source_type, source_id, title):
            return
        created.append(create_task(
            conn, title, detail=detail, source_type=source_type,
            source_id=source_id, priority=priority, assignee=assignee,
            due_date=_due(today, priority)))

    # High/critical-priority controls not yet implemented.
    for c in fw.list_controls(conn):
        if (c["priority"] in ("critical", "high")
                and c["implementation_status"] in
                ("not_started", "in_progress", "partially_implemented")):
            add(f"Implement control {c['code']}: {c['title']}",
                f"{c['framework_code']} control is "
                f"{c['implementation_status']}.",
                "control", c["id"], c["priority"], c["owner"])
    # Implemented controls with no current evidence.
    for c in fw.controls_without_evidence(conn):
        add(f"Collect evidence for control {c['code']}",
            "Control is implemented but has no current evidence record.",
            "control", c["id"], "medium", c["owner"])
    # Non-compliant / partial audit assessments.
    for s in pol.list_assessments(conn):
        if s["result"] in ("non_compliant", "partial"):
            priority = "high" if s["result"] == "non_compliant" else "medium"
            add(f"Remediate audit finding {s['control_code']} "
                f"({s['audit_title']})",
                f"Assessment result: {s['result']}. {s['notes']}",
                "audit", s["audit_id"], priority)
    # Policies overdue for review.
    for p in pol.policies_overdue_for_review(conn, today):
        add(f"Review policy: {p['title']}",
            f"Review date {p['review_date']} has passed.",
            "policy", p["id"], "high", p["owner"])
    # Expired evidence.
    for e in pol.expired_evidence(conn, today):
        add(f"Refresh expired evidence: {e['title']}",
            f"Evidence expired on {e['expiry_date']}.",
            "evidence", e["id"], "medium", e["owner"])
    # Open risks with high/critical residual score.
    for r in rsk.list_risks(conn, open_only=True, min_residual=10):
        priority = "critical" if r["residual_score"] >= 15 else "high"
        add(f"Treat risk: {r['title']}",
            f"Residual score {r['residual_score']} "
            f"({r['residual_level']}).",
            "risk", r["id"], priority, r["owner"])
    dbmod.audit(conn, "task.generate", f"{len(created)} task(s) created")
    return created
