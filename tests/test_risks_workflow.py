import pytest

import frameworks as fw
import policies as pol
import risks as rsk
import workflow as wf
from conftest import TODAY


# --- risk scoring primitives -----------------------------------------------------

@pytest.mark.parametrize("likelihood,impact,score", [
    (1, 1, 1), (3, 4, 12), (5, 5, 25), (2, 5, 10),
])
def test_risk_score(likelihood, impact, score):
    assert rsk.risk_score(likelihood, impact) == score


@pytest.mark.parametrize("score,level", [
    (1, "low"), (4, "low"), (5, "medium"), (9, "medium"),
    (10, "high"), (14, "high"), (15, "critical"), (25, "critical"),
])
def test_risk_level_bands(score, level):
    assert rsk.risk_level(score) == level


@pytest.mark.parametrize("likelihood,impact", [(0, 3), (6, 3), (3, 0), ("x", 3)])
def test_risk_score_validation(likelihood, impact):
    with pytest.raises(ValueError):
        rsk.risk_score(likelihood, impact)


# --- risk CRUD -------------------------------------------------------------------

def test_create_and_get_risk(conn):
    rid = rsk.create_risk(conn, "Ransomware", category="cyber", likelihood=4,
                          impact=5, residual_likelihood=2, residual_impact=5,
                          owner="CISO")
    risk = rsk.get_risk(conn, rid)
    assert risk["inherent_score"] == 20
    assert risk["inherent_level"] == "critical"
    assert risk["residual_score"] == 10
    assert risk["residual_level"] == "high"
    assert risk["status"] == "open"


def test_risk_residual_defaults_to_inherent(conn):
    rid = rsk.create_risk(conn, "R", likelihood=3, impact=3)
    risk = rsk.get_risk(conn, rid)
    assert risk["residual_score"] == 9


def test_residual_cannot_exceed_inherent(conn):
    with pytest.raises(ValueError, match="cannot exceed"):
        rsk.create_risk(conn, "R", likelihood=2, impact=2,
                        residual_likelihood=5, residual_impact=5)


@pytest.mark.parametrize("kwargs", [
    {"category": "space"}, {"status": "watching"}, {"treatment": "ignore"},
    {"likelihood": 9}, {"review_date": "later"},
])
def test_risk_validation(conn, kwargs):
    with pytest.raises(ValueError):
        rsk.create_risk(conn, "R", **kwargs)


def test_duplicate_risk_title_rejected(conn):
    rsk.create_risk(conn, "Same")
    with pytest.raises(ValueError, match="already exists"):
        rsk.create_risk(conn, "Same")


def test_list_risks_sorted_by_residual(conn):
    rsk.create_risk(conn, "Small", likelihood=2, impact=2,
                    residual_likelihood=1, residual_impact=2)
    rsk.create_risk(conn, "Big", likelihood=5, impact=5,
                    residual_likelihood=4, residual_impact=5)
    rsk.create_risk(conn, "ClosedBig", likelihood=5, impact=5,
                    residual_likelihood=5, residual_impact=5,
                    status="closed")
    assert [r["title"] for r in rsk.list_risks(conn)] == \
        ["ClosedBig", "Big", "Small"]
    assert [r["title"] for r in rsk.list_risks(conn, open_only=True)] == \
        ["Big", "Small"]
    assert [r["title"] for r in rsk.list_risks(conn, min_residual=10)] == \
        ["ClosedBig", "Big"]


def test_update_risk(conn):
    rid = rsk.create_risk(conn, "R", likelihood=4, impact=4,
                          residual_likelihood=3, residual_impact=3)
    rsk.update_risk(conn, rid, residual_likelihood=1, owner="New")
    risk = rsk.get_risk(conn, rid)
    assert risk["residual_score"] == 3
    assert risk["owner"] == "New"
    with pytest.raises(ValueError, match="cannot exceed"):
        rsk.update_risk(conn, rid, likelihood=1, impact=1)
    with pytest.raises(ValueError, match="unknown field"):
        rsk.update_risk(conn, rid, status="closed")


@pytest.mark.parametrize("start,target", [
    ("open", "mitigating"), ("open", "monitored"), ("open", "closed"),
    ("mitigating", "monitored"), ("monitored", "mitigating"),
    ("accepted", "open"), ("closed", "open"),
])
def test_risk_allowed_transitions(conn, start, target):
    treatment = "accept" if start == "accepted" else "mitigate"
    rid = rsk.create_risk(conn, f"R {start} {target}", status=start,
                          treatment=treatment)
    rsk.set_risk_status(conn, rid, target)
    assert rsk.get_risk(conn, rid)["status"] == target


def test_risk_accept_requires_accept_treatment(conn):
    rid = rsk.create_risk(conn, "R", treatment="mitigate")
    with pytest.raises(ValueError, match="treatment 'accept'"):
        rsk.set_risk_status(conn, rid, "accepted")
    rid2 = rsk.create_risk(conn, "R2", treatment="accept")
    rsk.set_risk_status(conn, rid2, "accepted")
    assert rsk.get_risk(conn, rid2)["status"] == "accepted"


def test_risk_forbidden_transition(conn):
    rid = rsk.create_risk(conn, "R", status="closed")
    with pytest.raises(ValueError, match="cannot move risk"):
        rsk.set_risk_status(conn, rid, "mitigating")


def test_risks_due_for_review_and_heatmap(conn):
    rsk.create_risk(conn, "Stale", review_date="2026-12-01",
                    likelihood=4, impact=4, residual_likelihood=2,
                    residual_impact=4)
    rsk.create_risk(conn, "Fresh", review_date="2027-06-01",
                    likelihood=2, impact=4, residual_likelihood=2,
                    residual_impact=4)
    rsk.create_risk(conn, "ClosedStale", review_date="2026-01-01",
                    status="closed")
    assert [r["title"] for r in rsk.risks_due_for_review(conn, TODAY)] \
        == ["Stale"]
    grid = rsk.heatmap(conn)
    assert grid[(2, 4)] == 2
    assert sum(grid.values()) == 2  # closed risk excluded
    assert rsk.heatmap(conn, residual=False)[(4, 4)] == 1


# --- control <-> risk links --------------------------------------------------------

def test_link_and_unlink_control_risk(conn, make_control):
    cid = make_control(code="A.1")
    rid = rsk.create_risk(conn, "R")
    rsk.link_control_risk(conn, cid, rid, effectiveness="high")
    controls = rsk.controls_for_risk(conn, rid)
    assert [c["code"] for c in controls] == ["A.1"]
    assert controls[0]["effectiveness"] == "high"
    linked = rsk.risks_for_control(conn, cid)
    assert linked[0]["title"] == "R"
    assert linked[0]["effectiveness"] == "high"
    rsk.unlink_control_risk(conn, cid, rid)
    assert rsk.controls_for_risk(conn, rid) == []
    with pytest.raises(ValueError, match="link not found"):
        rsk.unlink_control_risk(conn, cid, rid)


def test_link_validation(conn, make_control):
    cid = make_control()
    rid = rsk.create_risk(conn, "R")
    rsk.link_control_risk(conn, cid, rid)
    with pytest.raises(ValueError, match="already linked"):
        rsk.link_control_risk(conn, cid, rid)
    with pytest.raises(ValueError, match="control not found"):
        rsk.link_control_risk(conn, 9999, rid)
    with pytest.raises(ValueError, match="risk not found"):
        rsk.link_control_risk(conn, cid, 9999)
    with pytest.raises(ValueError):
        rsk.link_control_risk(conn, cid, rid, effectiveness="total")


def test_risks_and_controls_without_links(conn, make_control):
    linked_ctl = make_control(code="LINKED")
    make_control(code="LONELY")
    make_control(code="NA", implementation_status="not_applicable")
    linked_risk = rsk.create_risk(conn, "Covered")
    rsk.create_risk(conn, "Uncovered")
    rsk.create_risk(conn, "ClosedUncovered", status="closed")
    rsk.link_control_risk(conn, linked_ctl, linked_risk)
    assert [r["title"] for r in rsk.risks_without_controls(conn)] == \
        ["Uncovered"]
    assert [c["code"] for c in rsk.controls_without_risks(conn)] == ["LONELY"]


def test_delete_risk_removes_links(conn, make_control):
    cid = make_control()
    rid = rsk.create_risk(conn, "R")
    rsk.link_control_risk(conn, cid, rid)
    rsk.delete_risk(conn, rid)
    assert rsk.risks_for_control(conn, cid) == []


# --- tasks -------------------------------------------------------------------------

def test_create_and_get_task(conn):
    tid = wf.create_task(conn, "Do it", priority="high", assignee="Sara",
                         due_date="2027-01-01")
    task = wf.get_task(conn, tid)
    assert task["status"] == "open"
    assert task["source_type"] == "manual"


@pytest.mark.parametrize("kwargs", [
    {"priority": "urgent"}, {"status": "doing"}, {"source_type": "email"},
    {"due_date": "soon"},
])
def test_task_validation(conn, kwargs):
    with pytest.raises(ValueError):
        wf.create_task(conn, "T", **kwargs)


def test_list_tasks_priority_order_and_filters(conn):
    wf.create_task(conn, "Low", priority="low")
    wf.create_task(conn, "Critical", priority="critical")
    wf.create_task(conn, "Done", priority="high", status="done")
    assert [t["title"] for t in wf.list_tasks(conn, open_only=True)] == \
        ["Critical", "Low"]
    assert [t["title"] for t in wf.list_tasks(conn, status="done")] == ["Done"]


@pytest.mark.parametrize("start,target", [
    ("open", "in_progress"), ("open", "done"), ("open", "cancelled"),
    ("in_progress", "done"), ("in_progress", "open"),
    ("done", "open"), ("cancelled", "open"),
])
def test_task_allowed_transitions(conn, start, target):
    tid = wf.create_task(conn, f"T {start} {target}", status=start)
    wf.set_task_status(conn, tid, target, today=TODAY)
    assert wf.get_task(conn, tid)["status"] == target


@pytest.mark.parametrize("start,target", [
    ("done", "in_progress"), ("done", "cancelled"),
    ("cancelled", "done"),
])
def test_task_forbidden_transitions(conn, start, target):
    tid = wf.create_task(conn, f"T {start} {target}", status=start)
    with pytest.raises(ValueError, match="cannot move task"):
        wf.set_task_status(conn, tid, target)


def test_task_closed_at_stamped_and_cleared(conn):
    tid = wf.create_task(conn, "T")
    wf.set_task_status(conn, tid, "done", today=TODAY)
    assert wf.get_task(conn, tid)["closed_at"] == TODAY
    wf.set_task_status(conn, tid, "open")
    assert wf.get_task(conn, tid)["closed_at"] == ""


def test_overdue_and_due_soon_tasks(conn):
    wf.create_task(conn, "Overdue", due_date="2026-12-01")
    wf.create_task(conn, "Soon", due_date="2026-12-25")
    wf.create_task(conn, "Later", due_date="2027-06-01")
    wf.create_task(conn, "DoneOld", due_date="2026-01-01", status="done")
    wf.create_task(conn, "NoDate")
    assert [t["title"] for t in wf.overdue_tasks(conn, TODAY)] == ["Overdue"]
    assert [t["title"] for t in wf.tasks_due_soon(conn, TODAY, 7)] == ["Soon"]


def test_update_and_delete_task(conn):
    tid = wf.create_task(conn, "T")
    wf.update_task(conn, tid, assignee="Omar", priority="critical")
    task = wf.get_task(conn, tid)
    assert (task["assignee"], task["priority"]) == ("Omar", "critical")
    with pytest.raises(ValueError, match="unknown field"):
        wf.update_task(conn, tid, status="done")
    wf.delete_task(conn, tid)
    assert wf.get_task(conn, tid) is None


# --- gap-driven task generation ------------------------------------------------------

def test_generate_tasks_from_gaps(conn, make_control):
    make_control(code="GAP", priority="critical",
                 implementation_status="not_started", owner="IT")
    make_control(code="OK", priority="low",
                 implementation_status="implemented", owner="IT")
    pol.create_policy(conn, "Stale Policy", status="published",
                      review_date="2026-01-01", owner="CISO")
    rsk.create_risk(conn, "Hot Risk", likelihood=5, impact=5,
                    residual_likelihood=4, residual_impact=4, owner="CISO")
    created = wf.generate_tasks(conn, TODAY)
    titles = [wf.get_task(conn, t)["title"] for t in created]
    assert any("Implement control GAP" in t for t in titles)
    assert any("Collect evidence for control OK" in t for t in titles)
    assert any("Review policy: Stale Policy" in t for t in titles)
    assert any("Treat risk: Hot Risk" in t for t in titles)
    # due dates follow priority: critical = +7 days
    gap_task = [wf.get_task(conn, t) for t in created
                if "GAP" in wf.get_task(conn, t)["title"]][0]
    assert gap_task["due_date"] == "2026-12-28"
    assert gap_task["assignee"] == "IT"


def test_generate_tasks_is_idempotent(conn, make_control):
    make_control(code="GAP", priority="high",
                 implementation_status="in_progress")
    first = wf.generate_tasks(conn, TODAY)
    second = wf.generate_tasks(conn, TODAY)
    assert len(first) == 1
    assert second == []


def test_generate_tasks_regenerates_after_completion(conn, make_control):
    make_control(code="GAP", priority="high",
                 implementation_status="in_progress")
    created = wf.generate_tasks(conn, TODAY)
    wf.set_task_status(conn, created[0], "done", today=TODAY)
    again = wf.generate_tasks(conn, TODAY)
    assert len(again) == 1


def test_generate_tasks_from_audit_findings_and_expired_evidence(
        conn, make_control):
    cid = make_control(code="A.1", priority="low",
                       implementation_status="implemented")
    pol.create_evidence(conn, "Fresh proof", control_id=cid,
                        expiry_date="2027-12-01")
    pol.create_evidence(conn, "Stale proof", control_id=cid,
                        expiry_date="2026-01-01")
    aid = pol.create_audit(conn, "Audit X", status="completed")
    pol.record_assessment(conn, aid, cid, result="non_compliant")
    titles = [wf.get_task(conn, t)["title"]
              for t in wf.generate_tasks(conn, TODAY)]
    assert any("Remediate audit finding A.1" in t for t in titles)
    assert any("Refresh expired evidence: Stale proof" in t for t in titles)


def test_generate_tasks_no_gaps_no_tasks(conn):
    assert wf.generate_tasks(conn, TODAY) == []


def test_demo_risks_and_tasks(demo_conn):
    assert len(rsk.list_risks(demo_conn)) == 12
    assert len(rsk.list_risks(demo_conn, open_only=True)) == 10
    top = rsk.list_risks(demo_conn, open_only=True)[0]
    assert top["residual_score"] == 12
    assert len(wf.list_tasks(demo_conn)) == 8
    assert len(wf.overdue_tasks(demo_conn, TODAY)) == 2
    created = wf.generate_tasks(demo_conn, TODAY)
    assert len(created) > 0
    assert wf.generate_tasks(demo_conn, TODAY) == []
    assert fw.list_controls(demo_conn)  # demo still intact
