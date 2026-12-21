import pytest

import db as dbmod
import frameworks as fw
from conftest import TODAY


# --- frameworks ---------------------------------------------------------------

def test_create_and_get_framework(conn):
    fid = fw.create_framework(conn, "iso27001", "ISO 27001", version="2022",
                              owner="CISO")
    row = fw.get_framework(conn, fid)
    assert row["code"] == "ISO27001"  # normalised to upper case
    assert row["name"] == "ISO 27001"
    assert row["status"] == "active"


def test_framework_by_code_case_insensitive(conn, make_framework):
    make_framework(code="NISTCSF")
    assert fw.get_framework_by_code(conn, "nistcsf")["code"] == "NISTCSF"
    assert fw.get_framework_by_code(conn, "nope") is None


def test_duplicate_framework_code_rejected(conn, make_framework):
    make_framework(code="SOC2")
    with pytest.raises(ValueError, match="already exists"):
        fw.create_framework(conn, "soc2", "Again")


@pytest.mark.parametrize("code,name", [("", "Name"), ("  ", "Name"),
                                       ("CODE", ""), ("CODE", "  ")])
def test_framework_requires_code_and_name(conn, code, name):
    with pytest.raises(ValueError, match="required"):
        fw.create_framework(conn, code, name)


def test_framework_bad_status_rejected(conn):
    with pytest.raises(ValueError, match="status must be one of"):
        fw.create_framework(conn, "X1", "X", status="live")


def test_list_frameworks_filter_by_status(conn, make_framework):
    make_framework(code="A1")
    make_framework(code="B1", status="archived")
    assert [f["code"] for f in fw.list_frameworks(conn)] == ["A1", "B1"]
    assert [f["code"] for f in fw.list_frameworks(conn, "archived")] == ["B1"]
    with pytest.raises(ValueError):
        fw.list_frameworks(conn, "bogus")


def test_update_framework(conn, make_framework):
    fid = make_framework(code="GDPR")
    fw.update_framework(conn, fid, owner="DPO", status="archived")
    row = fw.get_framework(conn, fid)
    assert (row["owner"], row["status"]) == ("DPO", "archived")


def test_update_framework_unknown_field_and_missing(conn, make_framework):
    fid = make_framework()
    with pytest.raises(ValueError, match="unknown field"):
        fw.update_framework(conn, fid, colour="red")
    with pytest.raises(ValueError, match="not found"):
        fw.update_framework(conn, 9999, owner="x")


def test_delete_framework_cascades_controls(conn, make_framework,
                                            make_control):
    fid = make_framework()
    make_control(framework_id=fid)
    fw.delete_framework(conn, fid)
    assert fw.list_frameworks(conn) == []
    assert fw.list_controls(conn) == []
    with pytest.raises(ValueError, match="not found"):
        fw.delete_framework(conn, fid)


def test_framework_actions_are_audited(conn, make_framework):
    fid = make_framework(code="AUD1")
    fw.update_framework(conn, fid, owner="New")
    actions = [a["action"] for a in dbmod.recent_audit(conn)]
    assert "framework.create" in actions
    assert "framework.update" in actions


# --- controls: creation & validation -------------------------------------------

def test_create_and_get_control(conn, make_control):
    cid = make_control(code="A.5.1", title="Policies", category="governance",
                       implementation_status="implemented", maturity=4,
                       priority="high")
    row = fw.get_control(conn, cid)
    assert row["code"] == "A.5.1"
    assert row["framework_code"] == "FW1"
    assert row["maturity"] == 4


def test_control_defaults(conn, make_control):
    row = fw.get_control(conn, make_control())
    assert row["implementation_status"] == "not_started"
    assert row["priority"] == "medium"
    assert row["test_frequency"] == "annual"
    assert row["maturity"] == 0


def test_control_unknown_framework_rejected(conn):
    with pytest.raises(ValueError, match="framework not found"):
        fw.create_control(conn, 4242, "C.1", "Title")


def test_duplicate_control_code_same_framework_rejected(conn, make_control):
    make_control(code="A.1")
    with pytest.raises(ValueError, match="already exists"):
        make_control(code="A.1")


def test_same_control_code_allowed_in_other_framework(conn, make_framework,
                                                      make_control):
    make_control(code="A.1")
    other = make_framework(code="OTHER")
    cid = make_control(framework_id=other, code="A.1")
    assert fw.get_control(conn, cid)["framework_code"] == "OTHER"


@pytest.mark.parametrize("kwargs", [
    {"category": "space"}, {"implementation_status": "done"},
    {"priority": "urgent"}, {"test_frequency": "daily"},
    {"maturity": 6}, {"maturity": -1}, {"maturity": "high"},
    {"last_tested_date": "21-12-2026"}, {"next_review_date": "soon"},
])
def test_control_validation(conn, make_control, kwargs):
    with pytest.raises(ValueError):
        make_control(**kwargs)


@pytest.mark.parametrize("code,title", [("", "T"), ("C.1", "")])
def test_control_requires_code_and_title(conn, make_framework, code, title):
    with pytest.raises(ValueError, match="required"):
        fw.create_control(conn, make_framework(), code, title)


def test_list_controls_filters(conn, make_control):
    make_control(code="A.1", title="Access reviews", priority="critical",
                 implementation_status="implemented", category="access_control")
    make_control(code="A.2", title="Backups", priority="low",
                 implementation_status="not_started", category="operations")
    assert len(fw.list_controls(conn)) == 2
    assert [c["code"] for c in fw.list_controls(conn, status="implemented")] \
        == ["A.1"]
    assert [c["code"] for c in fw.list_controls(conn, priority="low")] == ["A.2"]
    assert [c["code"] for c in fw.list_controls(conn, category="operations")] \
        == ["A.2"]
    assert [c["code"] for c in fw.list_controls(conn, search="access")] == ["A.1"]
    assert [c["code"] for c in fw.list_controls(conn, search="A.2")] == ["A.2"]
    assert fw.list_controls(conn, owner="Nobody") == []


def test_list_controls_bad_filter_rejected(conn):
    with pytest.raises(ValueError):
        fw.list_controls(conn, status="done")


def test_update_control(conn, make_control):
    cid = make_control()
    fw.update_control(conn, cid, owner="New Owner", maturity=3,
                      next_review_date="2027-01-01")
    row = fw.get_control(conn, cid)
    assert (row["owner"], row["maturity"], row["next_review_date"]) == \
        ("New Owner", 3, "2027-01-01")
    with pytest.raises(ValueError, match="unknown field"):
        fw.update_control(conn, cid, implementation_status="implemented")
    with pytest.raises(ValueError):
        fw.update_control(conn, cid, maturity=9)


def test_delete_control(conn, make_control):
    cid = make_control()
    fw.delete_control(conn, cid)
    assert fw.get_control(conn, cid) is None
    with pytest.raises(ValueError, match="not found"):
        fw.delete_control(conn, cid)


# --- control state machine -------------------------------------------------------

@pytest.mark.parametrize("start,target", [
    ("not_started", "in_progress"), ("not_started", "not_applicable"),
    ("in_progress", "partially_implemented"), ("in_progress", "implemented"),
    ("in_progress", "not_started"),
    ("partially_implemented", "implemented"),
    ("partially_implemented", "in_progress"),
    ("implemented", "partially_implemented"),
    ("implemented", "in_progress"),
    ("not_applicable", "not_started"),
])
def test_control_allowed_transitions(conn, make_control, start, target):
    cid = make_control(implementation_status=start)
    fw.set_control_status(conn, cid, target)
    assert fw.get_control(conn, cid)["implementation_status"] == target


@pytest.mark.parametrize("start,target", [
    ("not_started", "implemented"), ("not_started", "partially_implemented"),
    ("implemented", "not_started"), ("implemented", "not_applicable"),
    ("not_applicable", "implemented"),
    ("partially_implemented", "not_started"),
])
def test_control_forbidden_transitions(conn, make_control, start, target):
    cid = make_control(implementation_status=start)
    with pytest.raises(ValueError, match="cannot move control"):
        fw.set_control_status(conn, cid, target)


def test_control_same_status_is_noop(conn, make_control):
    cid = make_control(implementation_status="implemented",
                       last_tested_date="2026-01-01")
    fw.set_control_status(conn, cid, "implemented", today=TODAY)
    assert fw.get_control(conn, cid)["last_tested_date"] == "2026-01-01"


def test_implementing_stamps_last_tested(conn, make_control):
    cid = make_control(implementation_status="in_progress")
    fw.set_control_status(conn, cid, "implemented", today=TODAY)
    assert fw.get_control(conn, cid)["last_tested_date"] == TODAY


def test_set_control_status_validation(conn, make_control):
    cid = make_control()
    with pytest.raises(ValueError):
        fw.set_control_status(conn, cid, "done")
    with pytest.raises(ValueError, match="not found"):
        fw.set_control_status(conn, 9999, "in_progress")


# --- control gap queries ---------------------------------------------------------

def test_controls_due_for_review(conn, make_control):
    make_control(code="OLD", next_review_date="2026-12-01")
    make_control(code="FUTURE", next_review_date="2027-06-01")
    make_control(code="NA", next_review_date="2026-01-01",
                 implementation_status="not_applicable")
    make_control(code="NONE")
    due = fw.controls_due_for_review(conn, TODAY)
    assert [c["code"] for c in due] == ["OLD"]


def test_unowned_controls(conn, make_control):
    make_control(code="OWNED", owner="Someone")
    make_control(code="ORPHAN", owner="")
    make_control(code="NA", owner="", implementation_status="not_applicable")
    assert [c["code"] for c in fw.unowned_controls(conn)] == ["ORPHAN"]


def test_demo_controls_shape(demo_conn):
    controls = fw.list_controls(demo_conn)
    assert len(controls) == 29
    assert len(fw.list_frameworks(demo_conn)) == 4
    assert len(fw.controls_due_for_review(demo_conn, TODAY)) == 2
    assert [c["code"] for c in fw.unowned_controls(demo_conn)] == ["DE.CM"]
