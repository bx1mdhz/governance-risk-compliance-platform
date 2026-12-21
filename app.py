#!/usr/bin/env python3
"""Flask web UI — Governance, Risk & Compliance Platform, port 3131.

Defensive record-keeping for YOUR OWN organisation: frameworks, controls,
policies, audits, evidence and risks you type in yourself. This app never
scans, probes or contacts any system.
"""
from datetime import date

from flask import Flask, Response, abort, redirect, render_template, \
    request, url_for

import db as dbmod
import demo_data
import frameworks as fw
import policies as pol
import reports as rep
import risks as rsk
import scoring
import workflow as wf

app = Flask(__name__)


def conn():
    return dbmod.get_db()


def today():
    return date.today().isoformat()


def _int_or_none(value):
    return int(value) if value else None


@app.errorhandler(404)
def not_found(exc):
    return render_template("error.html", message="Page not found."), 404


@app.route("/")
def dashboard():
    with conn() as c:
        metrics = scoring.dashboard_metrics(c, today())
        audit = dbmod.recent_audit(c, 10)
        top_risks = rsk.list_risks(c, open_only=True)[:6]
        overdue = wf.overdue_tasks(c, today())
        expiring = pol.expiring_evidence(c, today(), within_days=30)
    return render_template("dashboard.html", m=metrics, audit=audit,
                           risks=top_risks, overdue=overdue,
                           expiring=expiring, today=today())


@app.route("/demo", methods=["POST"])
def load_demo():
    with conn() as c:
        demo_data.load_demo(c, today())
    return redirect(url_for("dashboard"))


# --- frameworks & controls -----------------------------------------------------

@app.route("/frameworks", methods=["GET", "POST"])
def framework_list():
    error = None
    with conn() as c:
        if request.method == "POST":
            try:
                fw.create_framework(
                    c, request.form["code"], request.form["name"],
                    version=request.form.get("version", ""),
                    description=request.form.get("description", ""),
                    owner=request.form.get("owner", ""))
                return redirect(url_for("framework_list"))
            except (ValueError, KeyError) as exc:
                error = str(exc)
        scores = scoring.framework_scores(c)
        frameworks = fw.list_frameworks(c)
    return render_template("frameworks.html", frameworks=frameworks,
                           scores=scores, error=error)


@app.route("/frameworks/<int:framework_id>")
def framework_detail(framework_id):
    with conn() as c:
        framework = fw.get_framework(c, framework_id)
        if framework is None:
            abort(404)
        controls = fw.list_controls(c, framework_id=framework_id)
        score = scoring.framework_score(c, framework_id)
        audits = [a for a in pol.list_audits(c)
                  if a["framework_id"] == framework_id]
    return render_template("framework_detail.html", f=framework,
                           controls=controls, score=score, audits=audits)


@app.route("/controls", methods=["GET", "POST"])
def control_list():
    error = None
    with conn() as c:
        if request.method == "POST":
            try:
                fw.create_control(
                    c, int(request.form["framework_id"]),
                    request.form["code"], request.form["title"],
                    category=request.form.get("category", "general"),
                    implementation_status=request.form.get(
                        "implementation_status", "not_started"),
                    maturity=int(request.form.get("maturity") or 0),
                    priority=request.form.get("priority", "medium"),
                    owner=request.form.get("owner", ""),
                    test_frequency=request.form.get("test_frequency",
                                                    "annual"),
                    next_review_date=request.form.get("next_review_date",
                                                      ""))
                return redirect(url_for("control_list"))
            except (ValueError, KeyError) as exc:
                error = str(exc)
        controls = fw.list_controls(
            c, status=request.args.get("status") or None,
            category=request.args.get("category") or None,
            priority=request.args.get("priority") or None,
            search=request.args.get("q") or None)
        frameworks = fw.list_frameworks(c)
    return render_template(
        "controls.html", controls=controls, frameworks=frameworks,
        statuses=fw.CONTROL_STATUSES, categories=fw.CONTROL_CATEGORIES,
        priorities=("low", "medium", "high", "critical"),
        frequencies=fw.TEST_FREQUENCIES, error=error,
        filters=request.args)


@app.route("/controls/<int:control_id>", methods=["GET", "POST"])
def control_detail(control_id):
    error = None
    with conn() as c:
        if request.method == "POST":
            try:
                action = request.form.get("action")
                if action == "status":
                    fw.set_control_status(
                        c, control_id, request.form["status"],
                        today=today())
                elif action == "link_risk":
                    rsk.link_control_risk(
                        c, control_id, int(request.form["risk_id"]),
                        request.form.get("effectiveness", "medium"))
                elif action == "unlink_risk":
                    rsk.unlink_control_risk(
                        c, control_id, int(request.form["risk_id"]))
                elif action == "add_evidence":
                    pol.create_evidence(
                        c, request.form["title"], control_id=control_id,
                        evidence_type=request.form.get("evidence_type",
                                                       "document"),
                        reference=request.form.get("reference", ""),
                        collected_date=request.form.get("collected_date",
                                                        ""),
                        expiry_date=request.form.get("expiry_date", ""),
                        owner=request.form.get("owner", ""))
                return redirect(url_for("control_detail",
                                        control_id=control_id))
            except (ValueError, KeyError) as exc:
                error = str(exc)
        control = fw.get_control(c, control_id)
        if control is None:
            abort(404)
        evidence = pol.list_evidence(c, control_id=control_id)
        linked_risks = rsk.risks_for_control(c, control_id)
        all_risks = rsk.list_risks(c)
        transitions = fw.CONTROL_TRANSITIONS[
            control["implementation_status"]]
    return render_template(
        "control_detail.html", c=control, evidence=evidence,
        risks=linked_risks, all_risks=all_risks,
        transitions=transitions, evidence_types=pol.EVIDENCE_TYPES,
        today=today(), error=error)


# --- policies ------------------------------------------------------------------

@app.route("/policies", methods=["GET", "POST"])
def policy_list():
    error = None
    with conn() as c:
        if request.method == "POST":
            try:
                pol.create_policy(
                    c, request.form["title"],
                    category=request.form.get("category", "general"),
                    version=request.form.get("version", "1.0"),
                    owner=request.form.get("owner", ""),
                    review_date=request.form.get("review_date", ""),
                    summary=request.form.get("summary", ""))
                return redirect(url_for("policy_list"))
            except (ValueError, KeyError) as exc:
                error = str(exc)
        policies = pol.list_policies(
            c, status=request.args.get("status") or None)
        overdue_ids = {p["id"] for p in
                       pol.policies_overdue_for_review(c, today())}
    return render_template("policies.html", policies=policies,
                           statuses=pol.POLICY_STATUSES,
                           categories=pol.POLICY_CATEGORIES,
                           overdue_ids=overdue_ids, error=error)


@app.route("/policies/<int:policy_id>", methods=["GET", "POST"])
def policy_detail(policy_id):
    error = None
    with conn() as c:
        if request.method == "POST":
            try:
                pol.set_policy_status(c, policy_id,
                                      request.form["status"], today=today())
                return redirect(url_for("policy_detail",
                                        policy_id=policy_id))
            except (ValueError, KeyError) as exc:
                error = str(exc)
        policy = pol.get_policy(c, policy_id)
        if policy is None:
            abort(404)
        transitions = pol.POLICY_TRANSITIONS[policy["status"]]
    return render_template("policy_detail.html", p=policy,
                           transitions=transitions, today=today(),
                           error=error)


# --- audits & evidence -----------------------------------------------------------

@app.route("/audits", methods=["GET", "POST"])
def audit_list():
    error = None
    with conn() as c:
        if request.method == "POST":
            try:
                pol.create_audit(
                    c, request.form["title"],
                    framework_id=_int_or_none(
                        request.form.get("framework_id")),
                    audit_type=request.form.get("audit_type", "internal"),
                    auditor=request.form.get("auditor", ""),
                    start_date=request.form.get("start_date", ""),
                    scope=request.form.get("scope", ""))
                return redirect(url_for("audit_list"))
            except (ValueError, KeyError) as exc:
                error = str(exc)
        audits = pol.list_audits(c, status=request.args.get("status") or None)
        summaries = {a["id"]: pol.assessment_summary(c, a["id"])
                     for a in audits}
        frameworks = fw.list_frameworks(c)
    return render_template("audits.html", audits=audits,
                           summaries=summaries, frameworks=frameworks,
                           types=pol.AUDIT_TYPES,
                           statuses=pol.AUDIT_STATUSES, error=error)


@app.route("/audits/<int:audit_id>", methods=["GET", "POST"])
def audit_detail(audit_id):
    error = None
    with conn() as c:
        if request.method == "POST":
            try:
                action = request.form.get("action")
                if action == "status":
                    pol.set_audit_status(
                        c, audit_id, request.form["status"], today=today(),
                        conclusion=request.form.get("conclusion") or None)
                elif action == "assess":
                    pol.record_assessment(
                        c, audit_id, int(request.form["control_id"]),
                        result=request.form.get("result", "not_tested"),
                        notes=request.form.get("notes", ""),
                        assessor=request.form.get("assessor", ""),
                        assessed_date=today())
                return redirect(url_for("audit_detail", audit_id=audit_id))
            except (ValueError, KeyError) as exc:
                error = str(exc)
        audit = pol.get_audit(c, audit_id)
        if audit is None:
            abort(404)
        assessments = pol.list_assessments(c, audit_id=audit_id)
        summary = pol.assessment_summary(c, audit_id)
        controls = fw.list_controls(
            c, framework_id=audit["framework_id"]) \
            if audit["framework_id"] else fw.list_controls(c)
        transitions = pol.AUDIT_TRANSITIONS[audit["status"]]
    return render_template(
        "audit_detail.html", a=audit, assessments=assessments,
        summary=summary, controls=controls, transitions=transitions,
        results=pol.ASSESSMENT_RESULTS, error=error)


@app.route("/evidence", methods=["GET", "POST"])
def evidence_list():
    error = None
    with conn() as c:
        if request.method == "POST":
            try:
                pol.create_evidence(
                    c, request.form["title"],
                    control_id=_int_or_none(request.form.get("control_id")),
                    evidence_type=request.form.get("evidence_type",
                                                   "document"),
                    reference=request.form.get("reference", ""),
                    collected_date=request.form.get("collected_date", ""),
                    expiry_date=request.form.get("expiry_date", ""),
                    owner=request.form.get("owner", ""))
                return redirect(url_for("evidence_list"))
            except (ValueError, KeyError) as exc:
                error = str(exc)
        evidence = pol.list_evidence(c)
        states = {e["id"]: pol.evidence_state(e, today()) for e in evidence}
        controls = fw.list_controls(c)
        without = fw.controls_without_evidence(c)
    return render_template("evidence.html", evidence=evidence,
                           states=states, controls=controls,
                           without=without, types=pol.EVIDENCE_TYPES,
                           error=error)


# --- risks ---------------------------------------------------------------------

@app.route("/risks", methods=["GET", "POST"])
def risk_list():
    error = None
    with conn() as c:
        if request.method == "POST":
            try:
                rsk.create_risk(
                    c, request.form["title"],
                    category=request.form.get("category", "operational"),
                    description=request.form.get("description", ""),
                    likelihood=int(request.form.get("likelihood") or 3),
                    impact=int(request.form.get("impact") or 3),
                    residual_likelihood=int(
                        request.form.get("residual_likelihood") or 2),
                    residual_impact=int(
                        request.form.get("residual_impact") or 2),
                    treatment=request.form.get("treatment", "mitigate"),
                    owner=request.form.get("owner", ""),
                    review_date=request.form.get("review_date", ""))
                return redirect(url_for("risk_list"))
            except (ValueError, KeyError) as exc:
                error = str(exc)
        risks = rsk.list_risks(c, status=request.args.get("status") or None)
        heatmap = rsk.heatmap(c)
    return render_template("risks.html", risks=risks, heatmap=heatmap,
                           statuses=rsk.RISK_STATUSES,
                           categories=rsk.RISK_CATEGORIES,
                           treatments=rsk.RISK_TREATMENTS, error=error)


@app.route("/risks/<int:risk_id>", methods=["GET", "POST"])
def risk_detail(risk_id):
    error = None
    with conn() as c:
        if request.method == "POST":
            try:
                action = request.form.get("action")
                if action == "status":
                    rsk.set_risk_status(c, risk_id, request.form["status"])
                elif action == "link_control":
                    rsk.link_control_risk(
                        c, int(request.form["control_id"]), risk_id,
                        request.form.get("effectiveness", "medium"))
                elif action == "unlink_control":
                    rsk.unlink_control_risk(
                        c, int(request.form["control_id"]), risk_id)
                return redirect(url_for("risk_detail", risk_id=risk_id))
            except (ValueError, KeyError) as exc:
                error = str(exc)
        risk = rsk.get_risk(c, risk_id)
        if risk is None:
            abort(404)
        controls = rsk.controls_for_risk(c, risk_id)
        all_controls = fw.list_controls(c)
        transitions = rsk.RISK_TRANSITIONS[risk["status"]]
    return render_template("risk_detail.html", r=risk, controls=controls,
                           all_controls=all_controls,
                           transitions=transitions, error=error)


# --- tasks ---------------------------------------------------------------------

@app.route("/tasks", methods=["GET", "POST"])
def task_list():
    error = None
    with conn() as c:
        if request.method == "POST":
            try:
                if request.form.get("action") == "generate":
                    wf.generate_tasks(c, today())
                else:
                    wf.create_task(
                        c, request.form["title"],
                        detail=request.form.get("detail", ""),
                        priority=request.form.get("priority", "medium"),
                        assignee=request.form.get("assignee", ""),
                        due_date=request.form.get("due_date", ""))
                return redirect(url_for("task_list"))
            except (ValueError, KeyError) as exc:
                error = str(exc)
        tasks = wf.list_tasks(c, status=request.args.get("status") or None)
        overdue_ids = {t["id"] for t in wf.overdue_tasks(c, today())}
    return render_template("tasks.html", tasks=tasks,
                           statuses=wf.TASK_STATUSES,
                           priorities=("low", "medium", "high", "critical"),
                           overdue_ids=overdue_ids, error=error)


@app.route("/tasks/<int:task_id>", methods=["GET", "POST"])
def task_detail(task_id):
    error = None
    with conn() as c:
        if request.method == "POST":
            try:
                wf.set_task_status(c, task_id, request.form["status"],
                                   today=today())
                return redirect(url_for("task_detail", task_id=task_id))
            except (ValueError, KeyError) as exc:
                error = str(exc)
        task = wf.get_task(c, task_id)
        if task is None:
            abort(404)
        transitions = wf.TASK_TRANSITIONS[task["status"]]
        overdue = wf.is_overdue(task, today())
    return render_template("task_detail.html", t=task,
                           transitions=transitions, overdue=overdue,
                           error=error)


# --- posture / reports / history -------------------------------------------------

@app.route("/posture")
def posture():
    with conn() as c:
        metrics = scoring.dashboard_metrics(c, today())
        heatmap = rsk.heatmap(c)
        due_review = fw.controls_due_for_review(c, today())
        unowned = fw.unowned_controls(c)
        no_evidence = fw.controls_without_evidence(c)
        risks_no_controls = rsk.risks_without_controls(c)
        policies_overdue = pol.policies_overdue_for_review(c, today())
    return render_template(
        "posture.html", m=metrics, heatmap=heatmap, due_review=due_review,
        unowned=unowned, no_evidence=no_evidence,
        risks_no_controls=risks_no_controls,
        policies_overdue=policies_overdue, today=today())


@app.route("/reports")
def reports_page():
    with conn() as c:
        report = rep.markdown_report(c, today())
    return render_template("reports.html", report=report,
                           kinds=rep.CSV_KINDS)


@app.route("/reports/report.md")
def report_markdown():
    with conn() as c:
        body = rep.markdown_report(c, today())
    return Response(body, mimetype="text/markdown", headers={
        "Content-Disposition": "attachment; filename=grc-report.md"})


@app.route("/reports/<kind>.csv")
def report_csv(kind):
    with conn() as c:
        try:
            body = rep.export_csv(c, kind, today=today())
        except ValueError:
            abort(404)
    return Response(body, mimetype="text/csv", headers={
        "Content-Disposition": f"attachment; filename={kind}.csv"})


@app.route("/history")
def history():
    with conn() as c:
        audit = dbmod.recent_audit(c, 100)
    return render_template("history.html", audit=audit)


if __name__ == "__main__":
    with conn() as c:
        if dbmod.is_empty(c):
            demo_data.load_demo(c, today())
    app.run(host="127.0.0.1", port=3131)
