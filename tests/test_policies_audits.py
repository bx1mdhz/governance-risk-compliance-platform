import pytest

import policies as pol
from conftest import TODAY


# --- policies ------------------------------------------------------------------

def test_create_and_get_policy(conn):
    pid = pol.create_policy(conn, "Security Policy", category="security",
                            owner="CISO", review_date="2027-01-01")
    row = pol.get_policy(conn, pid)
    assert row["status"] == "draft"
    assert row["version"] == "1.0"


def test_duplicate_policy_title_rejected(conn):
    pol.create_policy(conn, "Same")
    with pytest.raises(ValueError, match="already exists"):
        pol.create_policy(conn, "Same")


@pytest.mark.parametrize("kwargs", [
    {"category": "legal"}, {"status": "live"}, {"version": ""},
    {"review_date": "tomorrow"}, {"effective_date": "2026-13-01"},
    {"effective_date": "2027-01-01", "review_date": "2026-01-01"},
])
def test_policy_validation(conn, kwargs):
    with pytest.raises(ValueError):
        pol.create_policy(conn, "P", **kwargs)


def test_list_policies_filters(conn):
    pol.create_policy(conn, "A", status="published", category="security")
    pol.create_policy(conn, "B", status="draft", category="privacy")
    assert len(pol.list_policies(conn)) == 2
    assert [p["title"] for p in pol.list_policies(conn, status="draft")] == ["B"]
    assert [p["title"] for p in pol.list_policies(conn, category="security")] \
        == ["A"]


@pytest.mark.parametrize("start,target", [
    ("draft", "in_review"), ("draft", "retired"),
    ("in_review", "approved"), ("in_review", "draft"),
    ("approved", "published"), ("approved", "in_review"),
    ("published", "in_review"), ("published", "retired"),
    ("retired", "draft"),
])
def test_policy_allowed_transitions(conn, start, target):
    pid = pol.create_policy(conn, f"P {start} {target}", status=start)
    pol.set_policy_status(conn, pid, target)
    assert pol.get_policy(conn, pid)["status"] == target


@pytest.mark.parametrize("start,target", [
    ("draft", "approved"), ("draft", "published"),
    ("in_review", "published"), ("published", "draft"),
    ("retired", "published"),
])
def test_policy_forbidden_transitions(conn, start, target):
    pid = pol.create_policy(conn, f"P {start} {target}", status=start)
    with pytest.raises(ValueError, match="cannot move policy"):
        pol.set_policy_status(conn, pid, target)


def test_publishing_stamps_effective_date(conn):
    pid = pol.create_policy(conn, "P", status="approved")
    pol.set_policy_status(conn, pid, "published", today=TODAY)
    assert pol.get_policy(conn, pid)["effective_date"] == TODAY


def test_publishing_keeps_existing_effective_date(conn):
    pid = pol.create_policy(conn, "P", status="approved",
                            effective_date="2026-01-01")
    pol.set_policy_status(conn, pid, "published", today=TODAY)
    assert pol.get_policy(conn, pid)["effective_date"] == "2026-01-01"


def test_update_and_delete_policy(conn):
    pid = pol.create_policy(conn, "P")
    pol.update_policy(conn, pid, version="2.0", owner="DPO")
    row = pol.get_policy(conn, pid)
    assert (row["version"], row["owner"]) == ("2.0", "DPO")
    with pytest.raises(ValueError, match="unknown field"):
        pol.update_policy(conn, pid, status="published")
    pol.delete_policy(conn, pid)
    assert pol.get_policy(conn, pid) is None
    with pytest.raises(ValueError, match="not found"):
        pol.delete_policy(conn, pid)


def test_policies_overdue_and_due_soon(conn):
    pol.create_policy(conn, "Overdue", status="published",
                      review_date="2026-12-01")
    pol.create_policy(conn, "Soon", status="approved",
                      review_date="2027-01-10")
    pol.create_policy(conn, "Later", status="published",
                      review_date="2027-12-01")
    pol.create_policy(conn, "DraftOld", status="draft",
                      review_date="2026-01-01")
    assert [p["title"] for p in
            pol.policies_overdue_for_review(conn, TODAY)] == ["Overdue"]
    assert [p["title"] for p in
            pol.policies_due_soon(conn, TODAY, 30)] == ["Soon"]


# --- audits & assessments --------------------------------------------------------

def test_create_and_get_audit(conn, make_framework):
    fid = make_framework(code="ISO27001")
    aid = pol.create_audit(conn, "Internal audit", framework_id=fid,
                           auditor="Team")
    row = pol.get_audit(conn, aid)
    assert row["framework_code"] == "ISO27001"
    assert row["status"] == "planned"


@pytest.mark.parametrize("kwargs", [
    {"audit_type": "surprise"}, {"status": "running"},
    {"start_date": "2027-01-01", "end_date": "2026-01-01"},
    {"framework_id": 9999},
])
def test_audit_validation(conn, kwargs):
    with pytest.raises(ValueError):
        pol.create_audit(conn, "A", **kwargs)


@pytest.mark.parametrize("start,target", [
    ("planned", "in_progress"), ("planned", "cancelled"),
    ("in_progress", "completed"), ("in_progress", "cancelled"),
    ("cancelled", "planned"),
])
def test_audit_allowed_transitions(conn, start, target):
    aid = pol.create_audit(conn, f"A {start} {target}", status=start)
    pol.set_audit_status(conn, aid, target)
    assert pol.get_audit(conn, aid)["status"] == target


@pytest.mark.parametrize("start,target", [
    ("planned", "completed"), ("completed", "in_progress"),
    ("completed", "planned"), ("cancelled", "completed"),
])
def test_audit_forbidden_transitions(conn, start, target):
    aid = pol.create_audit(conn, f"A {start} {target}", status=start)
    with pytest.raises(ValueError, match="cannot move audit"):
        pol.set_audit_status(conn, aid, target)


def test_audit_dates_stamped_on_transitions(conn):
    aid = pol.create_audit(conn, "A")
    pol.set_audit_status(conn, aid, "in_progress", today="2026-12-01")
    pol.set_audit_status(conn, aid, "completed", today=TODAY,
                         conclusion="All good")
    row = pol.get_audit(conn, aid)
    assert row["start_date"] == "2026-12-01"
    assert row["end_date"] == TODAY
    assert row["conclusion"] == "All good"


def test_record_assessment_and_upsert(conn, make_control):
    aid = pol.create_audit(conn, "A", status="in_progress")
    cid = make_control(code="A.1")
    pol.record_assessment(conn, aid, cid, result="partial",
                          assessor="Auditor", assessed_date=TODAY)
    pol.record_assessment(conn, aid, cid, result="compliant")
    rows = pol.list_assessments(conn, audit_id=aid)
    assert len(rows) == 1  # upsert, not a second row
    assert rows[0]["result"] == "compliant"
    assert rows[0]["control_code"] == "A.1"


@pytest.mark.parametrize("kwargs", [
    {"result": "passed"}, {"assessed_date": "yesterday"},
])
def test_assessment_validation(conn, make_control, kwargs):
    aid = pol.create_audit(conn, "A")
    cid = make_control()
    with pytest.raises(ValueError):
        pol.record_assessment(conn, aid, cid, **kwargs)
    with pytest.raises(ValueError, match="audit not found"):
        pol.record_assessment(conn, 9999, cid)
    with pytest.raises(ValueError, match="control not found"):
        pol.record_assessment(conn, aid, 9999)


def test_assessment_summary_pass_rate(conn, make_control):
    aid = pol.create_audit(conn, "A")
    for code, result in [("C1", "compliant"), ("C2", "partial"),
                         ("C3", "non_compliant"), ("C4", "not_tested")]:
        pol.record_assessment(conn, aid, make_control(code=code),
                              result=result)
    summary = pol.assessment_summary(conn, aid)
    assert summary["tested"] == 3
    assert summary["total"] == 4
    assert summary["pass_rate"] == 50.0  # (1 + 0.5) / 3


def test_assessment_summary_empty(conn):
    aid = pol.create_audit(conn, "A")
    summary = pol.assessment_summary(conn, aid)
    assert summary["total"] == 0
    assert summary["pass_rate"] is None


def test_delete_audit_cascades_assessments(conn, make_control):
    aid = pol.create_audit(conn, "A")
    pol.record_assessment(conn, aid, make_control(), result="compliant")
    pol.delete_audit(conn, aid)
    assert pol.list_assessments(conn) == []


def test_list_audits_filters(conn):
    pol.create_audit(conn, "Internal", audit_type="internal",
                     status="planned")
    pol.create_audit(conn, "External", audit_type="external",
                     status="completed")
    assert len(pol.list_audits(conn)) == 2
    assert [a["title"] for a in pol.list_audits(conn, status="completed")] \
        == ["External"]
    assert [a["title"] for a in
            pol.list_audits(conn, audit_type="internal")] == ["Internal"]


# --- evidence --------------------------------------------------------------------

def test_create_and_get_evidence(conn, make_control):
    cid = make_control(code="A.1")
    eid = pol.create_evidence(conn, "MFA report", control_id=cid,
                              evidence_type="report",
                              collected_date="2026-12-01",
                              expiry_date="2027-03-01")
    row = pol.get_evidence(conn, eid)
    assert row["control_code"] == "A.1"
    assert row["status"] == "current"


@pytest.mark.parametrize("kwargs", [
    {"evidence_type": "video"}, {"status": "lost"},
    {"control_id": 9999}, {"audit_id": 9999},
    {"collected_date": "2027-01-01", "expiry_date": "2026-01-01"},
])
def test_evidence_validation(conn, kwargs):
    with pytest.raises(ValueError):
        pol.create_evidence(conn, "E", **kwargs)


@pytest.mark.parametrize("expiry,status,expected", [
    ("2026-12-01", "current", "expired"),
    ("2027-01-05", "current", "expiring_soon"),
    ("2027-12-01", "current", "current"),
    ("", "current", "current"),
    ("2026-01-01", "superseded", "superseded"),
    ("2027-12-01", "archived", "archived"),
])
def test_evidence_state(conn, expiry, status, expected):
    eid = pol.create_evidence(conn, f"E {expiry} {status}",
                              expiry_date=expiry, status=status)
    row = pol.get_evidence(conn, eid)
    assert pol.evidence_state(row, TODAY) == expected


def test_expired_and_expiring_evidence(conn):
    pol.create_evidence(conn, "Expired", expiry_date="2026-12-01")
    pol.create_evidence(conn, "Soon", expiry_date="2027-01-10")
    pol.create_evidence(conn, "Fresh", expiry_date="2027-12-01")
    pol.create_evidence(conn, "OldSuperseded", expiry_date="2026-01-01",
                        status="superseded")
    assert [e["title"] for e in pol.expired_evidence(conn, TODAY)] == ["Expired"]
    assert [e["title"] for e in pol.expiring_evidence(conn, TODAY, 30)] \
        == ["Soon"]


def test_evidence_status_and_delete(conn):
    eid = pol.create_evidence(conn, "E")
    pol.set_evidence_status(conn, eid, "archived")
    assert pol.get_evidence(conn, eid)["status"] == "archived"
    with pytest.raises(ValueError):
        pol.set_evidence_status(conn, eid, "gone")
    pol.delete_evidence(conn, eid)
    assert pol.get_evidence(conn, eid) is None


def test_controls_without_evidence(conn, make_control):
    import frameworks as fw
    bare = make_control(code="BARE", implementation_status="implemented")
    covered = make_control(code="COVERED",
                           implementation_status="partially_implemented")
    make_control(code="NOTSTARTED", implementation_status="not_started")
    pol.create_evidence(conn, "Proof", control_id=covered)
    codes = [c["code"] for c in fw.controls_without_evidence(conn)]
    assert codes == ["BARE"]
    assert bare  # silence linters; id used implicitly via code


def test_demo_policies_audits_evidence(demo_conn):
    assert len(pol.list_policies(demo_conn)) == 9
    assert len(pol.policies_overdue_for_review(demo_conn, TODAY)) == 2
    assert len(pol.list_audits(demo_conn)) == 4
    assert len(pol.list_assessments(demo_conn)) == 14
    assert len(pol.list_evidence(demo_conn)) == 16
    assert len(pol.expired_evidence(demo_conn, TODAY)) == 1
    iso = [a for a in pol.list_audits(demo_conn)
           if a["framework_code"] == "ISO27001"][0]
    summary = pol.assessment_summary(demo_conn, iso["id"])
    assert summary["tested"] == 10
    assert summary["non_compliant"] == 2
