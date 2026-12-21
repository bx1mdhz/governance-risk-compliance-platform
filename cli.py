#!/usr/bin/env python3
"""CLI for the Governance, Risk & Compliance Platform.

Defensive record-keeping for your own organisation only; no scanning,
no network access.
"""
import argparse
import sys
from datetime import date

import db as dbmod
import demo_data
import frameworks as fw
import policies as pol
import reports as rep
import risks as rsk
import scoring
import workflow as wf


def _today(args):
    return args.today or date.today().isoformat()


def cmd_demo(conn, args):
    summary = demo_data.load_demo(conn, _today(args))
    print("DEMO data loaded:", ", ".join(
        f"{k}={v}" for k, v in summary.items()))
    return 0


def cmd_dashboard(conn, args):
    m = scoring.dashboard_metrics(conn, _today(args))
    p = m["posture"]
    print(f"Posture score: {p['score']}/100 (grade {p['grade']})")
    print(f"Compliance: {p['compliance']}%  Policy health: "
          f"{p['policy_health']}%  Evidence freshness: "
          f"{p['evidence_freshness']}%  Risk health: {p['risk_health']}%")
    print(f"Frameworks: {m['frameworks']}  Controls: {m['controls']}  "
          f"Policies: {m['policies']}  Audits: {m['audits']}  "
          f"Evidence: {m['evidence']}  Open risks: {m['risks_open']}  "
          f"Open tasks: {m['tasks_open']} (overdue {m['tasks_overdue']})")
    for s in m["framework_scores"]:
        print(f"  {s['code']}: {s['compliance']}% compliance, "
              f"{s['implemented']}/{s['controls']} implemented, "
              f"maturity {s['maturity']}/5, grade {s['grade']}")
    return 0


def cmd_frameworks(conn, args):
    for s in scoring.framework_scores(conn):
        print(f"{s['code']}\t{s['name']}\t{s['compliance']}%\t"
              f"{s['implemented']}/{s['controls']} implemented")
    return 0


def cmd_controls(conn, args):
    for c in fw.list_controls(conn, status=args.status,
                              priority=args.priority):
        print(f"{c['framework_code']}\t{c['code']}\t{c['title']}\t"
              f"{c['implementation_status']}\t{c['priority']}\t{c['owner']}")
    return 0


def cmd_policies(conn, args):
    overdue = {p["id"] for p in
               pol.policies_overdue_for_review(conn, _today(args))}
    for p in pol.list_policies(conn, status=args.status):
        flag = " OVERDUE-REVIEW" if p["id"] in overdue else ""
        print(f"{p['title']}\t{p['status']}\tv{p['version']}\t"
              f"review {p['review_date']}{flag}")
    return 0


def cmd_audits(conn, args):
    for a in pol.list_audits(conn, status=args.status):
        s = pol.assessment_summary(conn, a["id"])
        print(f"{a['title']}\t{a['audit_type']}\t{a['status']}\t"
              f"tested {s['tested']}/{s['total']}\tpass {s['pass_rate']}%")
    return 0


def cmd_evidence(conn, args):
    today = _today(args)
    for e in pol.list_evidence(conn):
        print(f"{e['title']}\t{e['control_code'] or '-'}\t"
              f"{pol.evidence_state(e, today)}\texpires {e['expiry_date']}")
    return 0


def cmd_risks(conn, args):
    for r in rsk.list_risks(conn, open_only=args.open):
        print(f"{r['title']}\t{r['category']}\t{r['status']}\t"
              f"inherent {r['inherent_score']} ({r['inherent_level']})\t"
              f"residual {r['residual_score']} ({r['residual_level']})\t"
              f"{r['owner']}")
    return 0


def cmd_tasks(conn, args):
    today = _today(args)
    for t in wf.list_tasks(conn, open_only=args.open):
        flag = " OVERDUE" if wf.is_overdue(t, today) else ""
        print(f"[{t['priority']}] {t['title']}\t{t['status']}\t"
              f"{t['assignee']}\tdue {t['due_date']}{flag}")
    return 0


def cmd_add_framework(conn, args):
    fid = fw.create_framework(conn, args.code, args.name,
                              version=args.version, owner=args.owner)
    print(f"framework created: id={fid} code={args.code.upper()}")
    return 0


def cmd_add_control(conn, args):
    framework = fw.get_framework_by_code(conn, args.framework)
    if framework is None:
        raise ValueError(f"framework not found: {args.framework}")
    cid = fw.create_control(
        conn, framework["id"], args.code, args.title,
        category=args.category, implementation_status=args.status,
        maturity=args.maturity, priority=args.priority, owner=args.owner)
    print(f"control created: id={cid} code={args.code}")
    return 0


def cmd_add_policy(conn, args):
    pid = pol.create_policy(conn, args.title, category=args.category,
                            owner=args.owner, review_date=args.review_date)
    print(f"policy created: id={pid}")
    return 0


def cmd_add_risk(conn, args):
    rid = rsk.create_risk(
        conn, args.title, category=args.category,
        likelihood=args.likelihood, impact=args.impact,
        residual_likelihood=args.residual_likelihood,
        residual_impact=args.residual_impact, owner=args.owner)
    risk = rsk.get_risk(conn, rid)
    print(f"risk created: id={rid} residual {risk['residual_score']} "
          f"({risk['residual_level']})")
    return 0


def cmd_add_task(conn, args):
    tid = wf.create_task(conn, args.title, priority=args.priority,
                         assignee=args.assignee, due_date=args.due_date)
    print(f"task created: id={tid}")
    return 0


def cmd_generate_tasks(conn, args):
    created = wf.generate_tasks(conn, _today(args))
    print(f"generated {len(created)} remediation task(s)")
    return 0


def cmd_report(conn, args):
    print(rep.markdown_report(conn, _today(args)))
    return 0


def cmd_export(conn, args):
    sys.stdout.write(rep.export_csv(conn, args.kind, today=_today(args)))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        description="Governance, Risk & Compliance Platform "
                    "(your own organisation only)")
    parser.add_argument("--db", default=None, help="SQLite database path")
    parser.add_argument("--today", default=None,
                        help="override today (YYYY-MM-DD)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("demo", help="replace data with DEMO data")
    sub.add_parser("dashboard", help="posture score and counts")
    sub.add_parser("frameworks", help="list frameworks with scores")
    p = sub.add_parser("controls", help="list controls")
    p.add_argument("--status", choices=fw.CONTROL_STATUSES)
    p.add_argument("--priority", choices=("low", "medium", "high",
                                          "critical"))
    p = sub.add_parser("policies", help="list policies")
    p.add_argument("--status", choices=pol.POLICY_STATUSES)
    p = sub.add_parser("audits", help="list audits")
    p.add_argument("--status", choices=pol.AUDIT_STATUSES)
    sub.add_parser("evidence", help="list evidence with freshness state")
    p = sub.add_parser("risks", help="list risks")
    p.add_argument("--open", action="store_true", help="open risks only")
    p = sub.add_parser("tasks", help="list tasks")
    p.add_argument("--open", action="store_true", help="open tasks only")

    p = sub.add_parser("add-framework")
    p.add_argument("code")
    p.add_argument("name")
    p.add_argument("--version", default="")
    p.add_argument("--owner", default="")

    p = sub.add_parser("add-control")
    p.add_argument("framework", help="framework code")
    p.add_argument("code")
    p.add_argument("title")
    p.add_argument("--category", default="general",
                   choices=fw.CONTROL_CATEGORIES)
    p.add_argument("--status", default="not_started",
                   choices=fw.CONTROL_STATUSES)
    p.add_argument("--maturity", type=int, default=0)
    p.add_argument("--priority", default="medium",
                   choices=("low", "medium", "high", "critical"))
    p.add_argument("--owner", default="")

    p = sub.add_parser("add-policy")
    p.add_argument("title")
    p.add_argument("--category", default="general",
                   choices=pol.POLICY_CATEGORIES)
    p.add_argument("--owner", default="")
    p.add_argument("--review-date", default="")

    p = sub.add_parser("add-risk")
    p.add_argument("title")
    p.add_argument("--category", default="operational",
                   choices=rsk.RISK_CATEGORIES)
    p.add_argument("--likelihood", type=int, default=3)
    p.add_argument("--impact", type=int, default=3)
    p.add_argument("--residual-likelihood", type=int, default=2)
    p.add_argument("--residual-impact", type=int, default=2)
    p.add_argument("--owner", default="")

    p = sub.add_parser("add-task")
    p.add_argument("title")
    p.add_argument("--priority", default="medium",
                   choices=("low", "medium", "high", "critical"))
    p.add_argument("--assignee", default="")
    p.add_argument("--due-date", default="")

    sub.add_parser("generate-tasks",
                   help="create tasks for current compliance gaps")
    sub.add_parser("report", help="print the Markdown report")
    p = sub.add_parser("export", help="export CSV")
    p.add_argument("kind", choices=rep.CSV_KINDS)
    return parser


COMMANDS = {
    "demo": cmd_demo, "dashboard": cmd_dashboard,
    "frameworks": cmd_frameworks, "controls": cmd_controls,
    "policies": cmd_policies, "audits": cmd_audits,
    "evidence": cmd_evidence, "risks": cmd_risks, "tasks": cmd_tasks,
    "add-framework": cmd_add_framework, "add-control": cmd_add_control,
    "add-policy": cmd_add_policy, "add-risk": cmd_add_risk,
    "add-task": cmd_add_task, "generate-tasks": cmd_generate_tasks,
    "report": cmd_report, "export": cmd_export,
}


def main(argv=None):
    args = build_parser().parse_args(argv)
    conn = dbmod.get_db(args.db)
    try:
        return COMMANDS[args.command](conn, args)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
