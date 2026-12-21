import pytest

import frameworks as fw
import policies as pol
import reports as rep
import risks as rsk
import scoring
import workflow as wf
from conftest import TODAY


@pytest.mark.parametrize("score,expected", [
    (100, "A"), (90, "A"), (89.9, "B"), (75, "B"), (74.9, "C"),
    (60, "C"), (59.9, "D"), (40, "D"), (39.9, "F"), (0, "F"),
    (None, "n/a"),
])
def test_grade_bands(score, expected):
    assert scoring.grade(score) == expected


def test_compliance_priority_weighted(conn, make_control):
    make_control(code="C1", priority="critical",
                 implementation_status="implemented")        # 4 x 100
    make_control(code="C2", priority="high",
                 implementation_status="partially_implemented")  # 3 x 50
    make_control(code="C3", priority="medium",
                 implementation_status="in_progress")        # 2 x 25
    make_control(code="C4", priority="low",
                 implementation_status="not_started")        # 1 x 0
    make_control(code="C5", priority="critical",
                 implementation_status="not_applicable")     # excluded
    # (400 + 150 + 50 + 0) / 10 = 60.0
    assert scoring.overall_compliance(conn) == 60.0


def test_compliance_none_without_applicable_controls(conn, make_control):
    assert scoring.overall_compliance(conn) is None
    make_control(implementation_status="not_applicable")
    assert scoring.overall_compliance(conn) is None


def test_framework_score(conn, make_framework, make_control):
    fid = make_framework(code="ISO27001")
    make_control(framework_id=fid, code="A.1", priority="high",
                 implementation_status="implemented", maturity=4)
    make_control(framework_id=fid, code="A.2", priority="high",
                 implementation_status="not_started", maturity=2)
    make_control(framework_id=fid, code="A.3",
                 implementation_status="not_applicable", maturity=0)
    score = scoring.framework_score(conn, fid)
    assert score["controls"] == 3
    assert score["applicable"] == 2
    assert score["implemented"] == 1
    assert score["compliance"] == 50.0
    assert score["maturity"] == 3.0


def test_framework_scores_only_active(conn, make_framework, make_control):
    active = make_framework(code="ACT")
    make_control(framework_id=active)
    archived = make_framework(code="OLD", status="archived")
    make_control(framework_id=archived)
    codes = [s["code"] for s in scoring.framework_scores(conn)]
    assert codes == ["ACT"]


def test_control_status_counts(conn, make_control):
    make_control(code="A", implementation_status="implemented")
    make_control(code="B", implementation_status="implemented")
    make_control(code="C", implementation_status="not_started")
    counts = scoring.control_status_counts(conn)
    assert counts["implemented"] == 2
    assert counts["not_started"] == 1
    assert counts["in_progress"] == 0


def test_policy_health(conn):
    assert scoring.policy_health(conn, TODAY) is None
    pol.create_policy(conn, "Fresh", status="published",
                      review_date="2027-06-01")       # 100
    pol.create_policy(conn, "Overdue", status="published",
                      review_date="2026-01-01")       # 100 halved = 50
    pol.create_policy(conn, "Draft", status="draft")  # 25
    pol.create_policy(conn, "Retired", status="retired")  # excluded
    assert scoring.policy_health(conn, TODAY) == 58.3


def test_evidence_freshness(conn):
    assert scoring.evidence_freshness(conn, TODAY) == 100.0
    pol.create_evidence(conn, "A", expiry_date="2027-06-01")
    pol.create_evidence(conn, "B", expiry_date="2027-06-01")
    pol.create_evidence(conn, "C")  # no expiry = fresh
    pol.create_evidence(conn, "D", expiry_date="2026-01-01")  # expired
    pol.create_evidence(conn, "E", expiry_date="2026-01-01",
                        status="superseded")  # not current, ignored
    assert scoring.evidence_freshness(conn, TODAY) == 75.0


def test_risk_health(conn):
    assert scoring.risk_health(conn) == 100.0
    rsk.create_risk(conn, "R1", likelihood=5, impact=4,
                    residual_likelihood=5, residual_impact=2)   # 10
    rsk.create_risk(conn, "R2", likelihood=5, impact=5,
                    residual_likelihood=5, residual_impact=4)   # 20
    rsk.create_risk(conn, "Closed", status="closed",
                    likelihood=5, impact=5, residual_likelihood=5,
                    residual_impact=5)                          # ignored
    # mean residual 15 -> 100 - 15/25*100 = 40
    assert scoring.risk_health(conn) == 40.0


def test_risk_level_counts(conn):
    rsk.create_risk(conn, "Low", likelihood=2, impact=2,
                    residual_likelihood=1, residual_impact=2)
    rsk.create_risk(conn, "Crit", likelihood=5, impact=5,
                    residual_likelihood=5, residual_impact=4)
    counts = scoring.risk_level_counts(conn)
    assert counts == {"low": 1, "medium": 0, "high": 0, "critical": 1}
    inherent = scoring.risk_level_counts(conn, residual=False)
    assert inherent["critical"] == 1 and inherent["low"] == 1


def test_posture_score_composition(conn, make_control):
    make_control(priority="medium", implementation_status="implemented")
    pol.create_policy(conn, "P", status="published",
                      review_date="2027-06-01")
    # compliance 100, policy 100, evidence 100, risk 100 -> 100
    posture = scoring.posture_score(conn, TODAY)
    assert posture["score"] == 100.0
    assert posture["grade"] == "A"


def test_posture_overdue_penalty_capped(conn, make_control):
    make_control(priority="medium", implementation_status="implemented")
    for i in range(8):
        wf.create_task(conn, f"Late {i}", due_date="2026-01-01")
    posture = scoring.posture_score(conn, TODAY)
    assert posture["overdue_tasks"] == 8
    assert posture["overdue_penalty"] == 10  # capped, not 16
    # 0.6*100 + 0.15*0 (no policies) + 0.1*100 + 0.15*100 - 10 = 75
    assert posture["score"] == 75.0


def test_posture_empty_database(conn):
    posture = scoring.posture_score(conn, TODAY)
    assert posture["compliance"] is None
    assert posture["policy_health"] is None
    # 0 + 0 + 0.1*100 + 0.15*100 = 25
    assert posture["score"] == 25.0
    assert posture["grade"] == "F"


def test_dashboard_metrics_demo(demo_conn):
    m = scoring.dashboard_metrics(demo_conn, TODAY)
    assert m["frameworks"] == 4
    assert m["controls"] == 29
    assert m["policies"] == 8  # retired excluded
    assert m["audits"] == 4
    assert m["audits_in_progress"] == 1
    assert m["evidence"] == 15
    assert m["evidence_expired"] == 1
    assert m["risks_open"] == 10
    assert m["tasks_open"] == 6
    assert m["tasks_overdue"] == 2
    assert m["posture"]["score"] == 67.1
    assert m["posture"]["grade"] == "C"
    assert m["posture"]["compliance"] == 68.2


def test_demo_reload_is_deterministic_and_replaces(demo_conn):
    import demo_data
    first = scoring.posture_score(demo_conn, TODAY)["score"]
    summary = demo_data.load_demo(demo_conn, TODAY)
    assert summary["controls"] == 29
    assert scoring.posture_score(demo_conn, TODAY)["score"] == first
    assert len(fw.list_controls(demo_conn)) == 29  # not doubled


# --- reports ---------------------------------------------------------------------

@pytest.mark.parametrize("kind,header", [
    ("frameworks", "code,name,version"),
    ("controls", "framework,code,title"),
    ("policies", "title,category,status"),
    ("audits", "title,framework,type"),
    ("assessments", "audit,control_code"),
    ("evidence", "title,control_code,type"),
    ("risks", "title,category,status"),
    ("tasks", "title,source_type,priority"),
])
def test_csv_exports_demo(demo_conn, kind, header):
    body = rep.export_csv(demo_conn, kind, today=TODAY)
    lines = body.strip().splitlines()
    assert lines[0].startswith(header)
    assert len(lines) > 1


def test_csv_export_row_counts(demo_conn):
    assert len(rep.export_csv(demo_conn, "controls").strip()
               .splitlines()) == 30  # header + 29
    assert len(rep.export_csv(demo_conn, "risks").strip()
               .splitlines()) == 13  # header + 12


def test_csv_unknown_kind_rejected(conn):
    with pytest.raises(ValueError, match="unknown export kind"):
        rep.export_csv(conn, "secrets")


def test_csv_escapes_commas(conn):
    rsk.create_risk(conn, "Risk, with comma")
    body = rep.export_csv(conn, "risks")
    assert '"Risk, with comma"' in body


def test_markdown_report_demo(demo_conn):
    report = rep.markdown_report(demo_conn, TODAY)
    assert "# Governance, Risk & Compliance Report" in report
    assert "Posture score: 67.1/100 (grade C)" in report
    assert "ISO27001" in report
    assert "Top open risks" in report
    assert "Policies overdue for review" in report
    assert "Access Control Policy (DEMO)" in report
    assert "OVERDUE" in report
    assert "KADIM Mohamed" in report


def test_markdown_report_empty(conn):
    report = rep.markdown_report(conn, TODAY)
    assert "No open risks." in report
    assert "No audits recorded." in report
    assert "n/a" in report
