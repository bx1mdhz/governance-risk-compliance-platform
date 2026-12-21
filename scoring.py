"""Compliance / posture scoring. Pure arithmetic over your own records.

- Control credit: implemented 100, partially_implemented 50,
  in_progress 25, not_started 0; not_applicable is excluded.
- Framework / overall compliance: priority-weighted mean credit
  (critical x4, high x3, medium x2, low x1).
- Policy health: published 100, approved 75, in_review 50, draft 25
  (retired excluded); an overdue review halves that policy's credit.
- Evidence freshness: share of current evidence not yet expired
  (100 when there is no current evidence to be stale).
- Risk health: 100 - mean residual score of open risks scaled to 100
  (100 when no risk is open).
- Posture = 0.60*compliance + 0.15*policy + 0.10*evidence
  + 0.15*risk health - overdue-task penalty (2 pts each, cap 10),
  clamped to 0..100. With no controls at all, compliance counts as 0.
"""
import frameworks as fw
import policies as pol
import risks as rsk

CONTROL_CREDIT = {"implemented": 100.0, "partially_implemented": 50.0,
                  "in_progress": 25.0, "not_started": 0.0}
PRIORITY_WEIGHT = {"critical": 4, "high": 3, "medium": 2, "low": 1}
POLICY_CREDIT = {"published": 100.0, "approved": 75.0, "in_review": 50.0,
                 "draft": 25.0}


def grade(score):
    if score is None:
        return "n/a"
    if score >= 90:
        return "A"
    if score >= 75:
        return "B"
    if score >= 60:
        return "C"
    if score >= 40:
        return "D"
    return "F"


def compliance_of_controls(controls):
    """Priority-weighted compliance % for an iterable of control rows."""
    total_weight = 0
    weighted = 0.0
    for c in controls:
        status = c["implementation_status"]
        if status == "not_applicable":
            continue
        weight = PRIORITY_WEIGHT[c["priority"]]
        total_weight += weight
        weighted += weight * CONTROL_CREDIT[status]
    if total_weight == 0:
        return None
    return round(weighted / total_weight, 1)


def framework_score(conn, framework_id):
    controls = fw.list_controls(conn, framework_id=framework_id)
    applicable = [c for c in controls
                  if c["implementation_status"] != "not_applicable"]
    return {
        "framework_id": framework_id,
        "controls": len(controls),
        "applicable": len(applicable),
        "implemented": sum(1 for c in controls
                           if c["implementation_status"] == "implemented"),
        "compliance": compliance_of_controls(controls),
        "maturity": (round(sum(c["maturity"] for c in applicable)
                           / len(applicable), 2) if applicable else None),
    }


def framework_scores(conn):
    out = []
    for f in fw.list_frameworks(conn, status="active"):
        score = framework_score(conn, f["id"])
        score["code"] = f["code"]
        score["name"] = f["name"]
        score["grade"] = grade(score["compliance"])
        out.append(score)
    return out


def overall_compliance(conn):
    return compliance_of_controls(fw.list_controls(conn))


def control_status_counts(conn):
    counts = {s: 0 for s in fw.CONTROL_STATUSES}
    for c in fw.list_controls(conn):
        counts[c["implementation_status"]] += 1
    return counts


def policy_health(conn, today):
    policies = [p for p in pol.list_policies(conn)
                if p["status"] != "retired"]
    if not policies:
        return None
    total = 0.0
    for p in policies:
        credit = POLICY_CREDIT[p["status"]]
        if (p["status"] in ("published", "approved") and p["review_date"]
                and p["review_date"] < today):
            credit /= 2
        total += credit
    return round(total / len(policies), 1)


def evidence_freshness(conn, today):
    current = pol.list_evidence(conn, status="current")
    if not current:
        return 100.0
    fresh = sum(1 for e in current
                if pol.evidence_state(e, today) != "expired")
    return round(100.0 * fresh / len(current), 1)


def risk_health(conn):
    open_risks = rsk.list_risks(conn, open_only=True)
    if not open_risks:
        return 100.0
    mean_residual = (sum(r["residual_score"] for r in open_risks)
                     / len(open_risks))
    return round(100.0 - mean_residual / 25.0 * 100.0, 1)


def risk_level_counts(conn, residual=True, open_only=True):
    counts = {"low": 0, "medium": 0, "high": 0, "critical": 0}
    for r in rsk.list_risks(conn, open_only=open_only):
        level = r["residual_level"] if residual else r["inherent_level"]
        counts[level] += 1
    return counts


def overdue_task_count(conn, today):
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM tasks WHERE status IN "
        "('open','in_progress') AND due_date != '' AND due_date < ?",
        (today,)).fetchone()
    return row["n"]


def posture_score(conn, today):
    compliance = overall_compliance(conn)
    policy = policy_health(conn, today)
    evidence = evidence_freshness(conn, today)
    risk = risk_health(conn)
    overdue = overdue_task_count(conn, today)
    penalty = min(10, 2 * overdue)
    score = (0.60 * (compliance or 0.0)
             + 0.15 * (policy if policy is not None else 0.0)
             + 0.10 * evidence
             + 0.15 * risk
             - penalty)
    score = round(max(0.0, min(100.0, score)), 1)
    return {"score": score, "grade": grade(score),
            "compliance": compliance, "policy_health": policy,
            "evidence_freshness": evidence, "risk_health": risk,
            "overdue_tasks": overdue, "overdue_penalty": penalty}


def dashboard_metrics(conn, today):
    posture = posture_score(conn, today)

    def count(sql, params=()):
        return conn.execute(sql, params).fetchone()["n"]

    return {
        "posture": posture,
        "frameworks": count("SELECT COUNT(*) n FROM frameworks "
                            "WHERE status='active'"),
        "controls": count("SELECT COUNT(*) n FROM controls"),
        "control_status": control_status_counts(conn),
        "policies": count("SELECT COUNT(*) n FROM policies "
                          "WHERE status != 'retired'"),
        "policies_overdue": len(pol.policies_overdue_for_review(conn, today)),
        "audits": count("SELECT COUNT(*) n FROM audits"),
        "audits_in_progress": count(
            "SELECT COUNT(*) n FROM audits WHERE status='in_progress'"),
        "evidence": count("SELECT COUNT(*) n FROM evidence "
                          "WHERE status='current'"),
        "evidence_expired": len(pol.expired_evidence(conn, today)),
        "risks_open": len(rsk.list_risks(conn, open_only=True)),
        "risk_levels": risk_level_counts(conn),
        "tasks_open": count("SELECT COUNT(*) n FROM tasks WHERE status IN "
                            "('open','in_progress')"),
        "tasks_overdue": posture["overdue_tasks"],
        "controls_due_review": len(fw.controls_due_for_review(conn, today)),
        "framework_scores": framework_scores(conn),
    }
