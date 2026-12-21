"""Markdown report and CSV exports over your own GRC records."""
import csv
import io

import frameworks as fw
import policies as pol
import risks as rsk
import scoring
import workflow as wf

CSV_KINDS = ("frameworks", "controls", "policies", "audits", "assessments",
             "evidence", "risks", "tasks")


def _csv(headers, rows):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    writer.writerows(rows)
    return buf.getvalue()


def export_csv(conn, kind, today=""):
    if kind not in CSV_KINDS:
        raise ValueError(f"unknown export kind: {kind}")
    if kind == "frameworks":
        scores = {s["framework_id"]: s
                  for s in scoring.framework_scores(conn)}
        rows = []
        for f in fw.list_frameworks(conn):
            s = scores.get(f["id"], {})
            rows.append([f["code"], f["name"], f["version"], f["status"],
                         f["owner"], s.get("controls", ""),
                         s.get("compliance", "")])
        return _csv(["code", "name", "version", "status", "owner",
                     "controls", "compliance_pct"], rows)
    if kind == "controls":
        rows = [[c["framework_code"], c["code"], c["title"], c["category"],
                 c["implementation_status"], c["maturity"], c["priority"],
                 c["owner"], c["test_frequency"], c["last_tested_date"],
                 c["next_review_date"]]
                for c in fw.list_controls(conn)]
        return _csv(["framework", "code", "title", "category", "status",
                     "maturity", "priority", "owner", "test_frequency",
                     "last_tested_date", "next_review_date"], rows)
    if kind == "policies":
        rows = [[p["title"], p["category"], p["status"], p["version"],
                 p["owner"], p["effective_date"], p["review_date"]]
                for p in pol.list_policies(conn)]
        return _csv(["title", "category", "status", "version", "owner",
                     "effective_date", "review_date"], rows)
    if kind == "audits":
        rows = []
        for a in pol.list_audits(conn):
            s = pol.assessment_summary(conn, a["id"])
            rows.append([a["title"], a["framework_code"] or "",
                         a["audit_type"], a["status"], a["auditor"],
                         a["start_date"], a["end_date"], s["tested"],
                         s["pass_rate"] if s["pass_rate"] is not None else ""])
        return _csv(["title", "framework", "type", "status", "auditor",
                     "start_date", "end_date", "controls_tested",
                     "pass_rate_pct"], rows)
    if kind == "assessments":
        rows = [[s["audit_title"], s["control_code"], s["control_title"],
                 s["result"], s["assessor"], s["assessed_date"], s["notes"]]
                for s in pol.list_assessments(conn)]
        return _csv(["audit", "control_code", "control_title", "result",
                     "assessor", "assessed_date", "notes"], rows)
    if kind == "evidence":
        rows = [[e["title"], e["control_code"] or "", e["evidence_type"],
                 e["reference"], e["collected_date"], e["expiry_date"],
                 e["owner"], e["status"],
                 pol.evidence_state(e, today) if today else ""]
                for e in pol.list_evidence(conn)]
        return _csv(["title", "control_code", "type", "reference",
                     "collected_date", "expiry_date", "owner", "status",
                     "state"], rows)
    if kind == "risks":
        rows = [[r["title"], r["category"], r["status"], r["treatment"],
                 r["likelihood"], r["impact"], r["inherent_score"],
                 r["inherent_level"], r["residual_likelihood"],
                 r["residual_impact"], r["residual_score"],
                 r["residual_level"], r["owner"], r["review_date"]]
                for r in rsk.list_risks(conn)]
        return _csv(["title", "category", "status", "treatment",
                     "likelihood", "impact", "inherent_score",
                     "inherent_level", "residual_likelihood",
                     "residual_impact", "residual_score", "residual_level",
                     "owner", "review_date"], rows)
    rows = [[t["title"], t["source_type"], t["priority"], t["status"],
             t["assignee"], t["due_date"]]
            for t in wf.list_tasks(conn)]
    return _csv(["title", "source_type", "priority", "status", "assignee",
                 "due_date"], rows)


def _fmt(value):
    return "n/a" if value is None else str(value)


def markdown_report(conn, today):
    m = scoring.dashboard_metrics(conn, today)
    p = m["posture"]
    lines = [
        "# Governance, Risk & Compliance Report",
        "",
        f"Generated: {today} · Records for your own organisation only.",
        "",
        "## Headline posture",
        "",
        f"- **Posture score: {p['score']}/100 (grade {p['grade']})**",
        f"- Overall compliance: {_fmt(p['compliance'])}%",
        f"- Policy health: {_fmt(p['policy_health'])}%",
        f"- Evidence freshness: {p['evidence_freshness']}%",
        f"- Risk health: {p['risk_health']}%",
        f"- Overdue tasks: {p['overdue_tasks']} "
        f"(penalty {p['overdue_penalty']} pts)",
        "",
        "## Frameworks",
        "",
        "| Code | Framework | Controls | Implemented | Compliance | "
        "Maturity | Grade |",
        "|---|---|---|---|---|---|---|",
    ]
    for s in m["framework_scores"]:
        lines.append(
            f"| {s['code']} | {s['name']} | {s['controls']} | "
            f"{s['implemented']} | {_fmt(s['compliance'])}% | "
            f"{_fmt(s['maturity'])}/5 | {s['grade']} |")
    lines += ["", "## Control status", ""]
    for status, n in m["control_status"].items():
        lines.append(f"- {status}: {n}")
    lines += ["", "## Top open risks (residual)", ""]
    top = rsk.list_risks(conn, open_only=True)[:10]
    if top:
        lines += ["| Risk | Category | Inherent | Residual | Level | Owner |",
                  "|---|---|---|---|---|---|"]
        for r in top:
            lines.append(
                f"| {r['title']} | {r['category']} | {r['inherent_score']} "
                f"| {r['residual_score']} | {r['residual_level']} | "
                f"{r['owner']} |")
    else:
        lines.append("No open risks.")
    lines += ["", "## Policies overdue for review", ""]
    overdue_policies = pol.policies_overdue_for_review(conn, today)
    if overdue_policies:
        for policy in overdue_policies:
            lines.append(f"- {policy['title']} (review was due "
                         f"{policy['review_date']}, owner "
                         f"{policy['owner'] or 'unassigned'})")
    else:
        lines.append("None.")
    lines += ["", "## Audits", ""]
    audits = pol.list_audits(conn)
    if audits:
        lines += ["| Audit | Type | Status | Tested | Pass rate |",
                  "|---|---|---|---|---|"]
        for a in audits:
            s = pol.assessment_summary(conn, a["id"])
            lines.append(
                f"| {a['title']} | {a['audit_type']} | {a['status']} | "
                f"{s['tested']}/{s['total']} | {_fmt(s['pass_rate'])}% |")
    else:
        lines.append("No audits recorded.")
    lines += ["", "## Evidence", "",
              f"- Current evidence records: {m['evidence']}",
              f"- Expired: {m['evidence_expired']}",
              f"- Expiring within 30 days: "
              f"{len(pol.expiring_evidence(conn, today))}",
              "", "## Remediation tasks", "",
              f"- Open: {m['tasks_open']} · Overdue: {m['tasks_overdue']}"]
    for t in wf.overdue_tasks(conn, today)[:10]:
        lines.append(f"- OVERDUE [{t['priority']}] {t['title']} "
                     f"(due {t['due_date']}, {t['assignee'] or 'unassigned'})")
    lines += ["", "---",
              "Defensive record-keeping for your own organisation. "
              "By KADIM Mohamed.", ""]
    return "\n".join(lines)
