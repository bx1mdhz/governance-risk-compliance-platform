"""Risk register and control-to-risk links (own organisation)."""
import sqlite3

import db as dbmod
from validation import choice, int_range, req, valid_date

RISK_CATEGORIES = ("strategic", "operational", "financial", "compliance",
                   "cyber", "third_party", "privacy", "reputational")
RISK_STATUSES = ("open", "mitigating", "monitored", "accepted", "closed")
RISK_TREATMENTS = ("mitigate", "transfer", "accept", "avoid")
EFFECTIVENESS = ("low", "medium", "high")
RISK_TRANSITIONS = {
    "open": ("mitigating", "monitored", "accepted", "closed"),
    "mitigating": ("monitored", "accepted", "closed", "open"),
    "monitored": ("mitigating", "accepted", "closed", "open"),
    "accepted": ("open", "closed", "monitored"),
    "closed": ("open",),
}
OPEN_RISK_STATUSES = ("open", "mitigating", "monitored")


def risk_score(likelihood, impact):
    likelihood = int_range(likelihood, 1, 5, "likelihood")
    impact = int_range(impact, 1, 5, "impact")
    return likelihood * impact


def risk_level(score):
    score = int_range(score, 1, 25, "score")
    if score >= 15:
        return "critical"
    if score >= 10:
        return "high"
    if score >= 5:
        return "medium"
    return "low"


def create_risk(conn, title, category="operational", description="",
                likelihood=3, impact=3, residual_likelihood=None,
                residual_impact=None, status="open", treatment="mitigate",
                owner="", review_date=""):
    title = req(title, "title")
    choice(category, RISK_CATEGORIES, "category")
    choice(status, RISK_STATUSES, "status")
    choice(treatment, RISK_TREATMENTS, "treatment")
    likelihood = int_range(likelihood, 1, 5, "likelihood")
    impact = int_range(impact, 1, 5, "impact")
    if residual_likelihood is None:
        residual_likelihood = likelihood
    if residual_impact is None:
        residual_impact = impact
    residual_likelihood = int_range(
        residual_likelihood, 1, 5, "residual_likelihood")
    residual_impact = int_range(residual_impact, 1, 5, "residual_impact")
    if residual_likelihood * residual_impact > likelihood * impact:
        raise ValueError(
            "residual risk score cannot exceed inherent risk score")
    review_date = valid_date(review_date, "review_date")
    now = dbmod.now_iso()
    try:
        cur = conn.execute(
            "INSERT INTO risks(title,category,description,likelihood,impact,"
            "residual_likelihood,residual_impact,status,treatment,owner,"
            "review_date,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,"
            "?,?,?,?)",
            (title, category, description.strip(), likelihood, impact,
             residual_likelihood, residual_impact, status, treatment,
             owner.strip(), review_date, now, now))
        conn.commit()
    except sqlite3.IntegrityError:
        raise ValueError(f"risk title already exists: {title}")
    dbmod.audit(conn, "risk.create", title)
    return cur.lastrowid


def _decorate(row):
    if row is None:
        return None
    d = dict(row)
    d["inherent_score"] = d["likelihood"] * d["impact"]
    d["residual_score"] = d["residual_likelihood"] * d["residual_impact"]
    d["inherent_level"] = risk_level(d["inherent_score"])
    d["residual_level"] = risk_level(d["residual_score"])
    return d


def get_risk(conn, risk_id):
    return _decorate(conn.execute(
        "SELECT * FROM risks WHERE id=?", (risk_id,)).fetchone())


def list_risks(conn, status=None, category=None, open_only=False,
               min_residual=None):
    sql = "SELECT * FROM risks WHERE 1=1"
    params = []
    if status:
        choice(status, RISK_STATUSES, "status")
        sql += " AND status=?"
        params.append(status)
    if category:
        choice(category, RISK_CATEGORIES, "category")
        sql += " AND category=?"
        params.append(category)
    if open_only:
        sql += " AND status IN ('open','mitigating','monitored')"
    rows = [_decorate(r) for r in conn.execute(sql, params).fetchall()]
    if min_residual is not None:
        rows = [r for r in rows if r["residual_score"] >= min_residual]
    return sorted(rows, key=lambda r: -r["residual_score"])


def update_risk(conn, risk_id, **fields):
    risk = get_risk(conn, risk_id)
    if risk is None:
        raise ValueError("risk not found")
    allowed = {"category", "description", "likelihood", "impact",
               "residual_likelihood", "residual_impact", "treatment",
               "owner", "review_date"}
    unknown = set(fields) - allowed
    if unknown:
        raise ValueError(f"unknown field(s): {', '.join(sorted(unknown))}")
    if "category" in fields:
        choice(fields["category"], RISK_CATEGORIES, "category")
    if "treatment" in fields:
        choice(fields["treatment"], RISK_TREATMENTS, "treatment")
    for f in ("likelihood", "impact", "residual_likelihood",
              "residual_impact"):
        if f in fields:
            fields[f] = int_range(fields[f], 1, 5, f)
    if "review_date" in fields:
        fields["review_date"] = valid_date(fields["review_date"],
                                           "review_date")
    merged = {**risk, **fields}
    if (merged["residual_likelihood"] * merged["residual_impact"]
            > merged["likelihood"] * merged["impact"]):
        raise ValueError(
            "residual risk score cannot exceed inherent risk score")
    if not fields:
        return risk_id
    sets = ", ".join(f"{k}=?" for k in fields)
    conn.execute(f"UPDATE risks SET {sets}, updated_at=? WHERE id=?",
                 (*fields.values(), dbmod.now_iso(), risk_id))
    conn.commit()
    dbmod.audit(conn, "risk.update", risk["title"])
    return risk_id


def set_risk_status(conn, risk_id, new_status):
    risk = get_risk(conn, risk_id)
    if risk is None:
        raise ValueError("risk not found")
    choice(new_status, RISK_STATUSES, "status")
    current = risk["status"]
    if new_status == current:
        return risk_id
    if new_status not in RISK_TRANSITIONS[current]:
        raise ValueError(f"cannot move risk from {current} to {new_status}")
    if new_status == "accepted" and risk["treatment"] != "accept":
        raise ValueError(
            "only a risk with treatment 'accept' can be accepted")
    conn.execute("UPDATE risks SET status=?, updated_at=? WHERE id=?",
                 (new_status, dbmod.now_iso(), risk_id))
    conn.commit()
    dbmod.audit(conn, "risk.status",
                f"{risk['title']}: {current} -> {new_status}")
    return risk_id


def delete_risk(conn, risk_id):
    risk = get_risk(conn, risk_id)
    if risk is None:
        raise ValueError("risk not found")
    conn.execute("DELETE FROM risks WHERE id=?", (risk_id,))
    conn.commit()
    dbmod.audit(conn, "risk.delete", risk["title"])


def risks_due_for_review(conn, today):
    valid_date(today, "today")
    rows = conn.execute(
        "SELECT * FROM risks WHERE review_date != '' AND review_date < ? "
        "AND status != 'closed' ORDER BY review_date", (today,)).fetchall()
    return [_decorate(r) for r in rows]


def heatmap(conn, residual=True, open_only=True):
    """5x5 counts keyed by (likelihood, impact)."""
    rows = list_risks(conn, open_only=open_only)
    grid = {(l, i): 0 for l in range(1, 6) for i in range(1, 6)}
    for r in rows:
        key = ((r["residual_likelihood"], r["residual_impact"]) if residual
               else (r["likelihood"], r["impact"]))
        grid[key] += 1
    return grid


# --- control <-> risk links ----------------------------------------------------

def link_control_risk(conn, control_id, risk_id, effectiveness="medium"):
    choice(effectiveness, EFFECTIVENESS, "effectiveness")
    if conn.execute("SELECT id FROM controls WHERE id=?",
                    (control_id,)).fetchone() is None:
        raise ValueError("control not found")
    if get_risk(conn, risk_id) is None:
        raise ValueError("risk not found")
    try:
        conn.execute(
            "INSERT INTO control_risks(control_id,risk_id,effectiveness) "
            "VALUES (?,?,?)", (control_id, risk_id, effectiveness))
        conn.commit()
    except sqlite3.IntegrityError:
        raise ValueError("control is already linked to this risk")
    dbmod.audit(conn, "control_risk.link",
                f"control {control_id} -> risk {risk_id}")
    return (control_id, risk_id)


def unlink_control_risk(conn, control_id, risk_id):
    cur = conn.execute(
        "DELETE FROM control_risks WHERE control_id=? AND risk_id=?",
        (control_id, risk_id))
    conn.commit()
    if cur.rowcount == 0:
        raise ValueError("link not found")
    dbmod.audit(conn, "control_risk.unlink",
                f"control {control_id} -> risk {risk_id}")


def controls_for_risk(conn, risk_id):
    return conn.execute(
        "SELECT c.*, f.code AS framework_code, cr.effectiveness "
        "FROM control_risks cr JOIN controls c ON c.id=cr.control_id "
        "JOIN frameworks f ON f.id=c.framework_id WHERE cr.risk_id=? "
        "ORDER BY f.code, c.code", (risk_id,)).fetchall()


def risks_for_control(conn, control_id):
    rows = conn.execute(
        "SELECT r.*, cr.effectiveness FROM control_risks cr "
        "JOIN risks r ON r.id=cr.risk_id WHERE cr.control_id=?",
        (control_id,)).fetchall()
    out = []
    for r in rows:
        d = _decorate(r)
        d["effectiveness"] = r["effectiveness"]
        out.append(d)
    return sorted(out, key=lambda r: -r["residual_score"])


def risks_without_controls(conn):
    rows = conn.execute(
        "SELECT r.* FROM risks r LEFT JOIN control_risks cr "
        "ON cr.risk_id=r.id WHERE cr.risk_id IS NULL "
        "AND r.status IN ('open','mitigating','monitored')").fetchall()
    return [_decorate(r) for r in rows]


def controls_without_risks(conn):
    return conn.execute(
        "SELECT c.*, f.code AS framework_code FROM controls c "
        "JOIN frameworks f ON f.id=c.framework_id "
        "LEFT JOIN control_risks cr ON cr.control_id=c.id "
        "WHERE cr.control_id IS NULL "
        "AND c.implementation_status != 'not_applicable' "
        "ORDER BY f.code, c.code").fetchall()
