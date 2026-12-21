import pytest

import app as webapp
import cli
import db as dbmod
import demo_data
from conftest import TODAY


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_path = str(tmp_path / "web.db")
    monkeypatch.setattr(dbmod, "DEFAULT_DB", db_path)
    conn = dbmod.get_db(db_path)
    demo_data.load_demo(conn, TODAY)
    conn.close()
    webapp.app.config["TESTING"] = True
    return webapp.app.test_client()


@pytest.mark.parametrize("path", [
    "/", "/frameworks", "/controls", "/policies", "/audits", "/evidence",
    "/risks", "/tasks", "/posture", "/reports", "/history",
    "/frameworks/1", "/controls/1", "/policies/1", "/audits/1",
    "/risks/1", "/tasks/1",
])
def test_pages_render(client, path):
    response = client.get(path)
    assert response.status_code == 200


def test_dashboard_shows_posture_and_signature(client):
    body = client.get("/").get_data(as_text=True)
    assert "GRC Dashboard" in body
    assert "signature.svg" in body
    assert "KADIM Mohamed" in body


def test_controls_filter_via_query(client):
    body = client.get("/controls?status=implemented").get_data(as_text=True)
    assert "A.5.1" in body
    assert "DE.CM" not in body  # not_started control filtered out


def test_unknown_pages_404(client):
    assert client.get("/nope").status_code == 404
    assert client.get("/controls/99999").status_code == 404
    assert client.get("/risks/99999").status_code == 404
    assert client.get("/reports/bogus.csv").status_code == 404


def test_report_downloads(client):
    md = client.get("/reports/report.md")
    assert md.status_code == 200
    assert "attachment" in md.headers["Content-Disposition"]
    assert "Posture score" in md.get_data(as_text=True)
    csv_body = client.get("/reports/controls.csv").get_data(as_text=True)
    assert csv_body.startswith("framework,code,title")


def test_create_framework_and_control_via_web(client):
    response = client.post("/frameworks", data={
        "code": "PCI", "name": "PCI DSS (test)", "version": "4.0",
        "owner": "Compliance"})
    assert response.status_code == 302
    body = client.get("/frameworks").get_data(as_text=True)
    assert "PCI DSS (test)" in body
    # duplicate code shows an error instead of crashing
    response = client.post("/frameworks", data={"code": "PCI",
                                                "name": "Again"})
    assert response.status_code == 200
    assert "already exists" in response.get_data(as_text=True)


def test_create_risk_and_task_via_web(client):
    response = client.post("/risks", data={
        "title": "Web risk", "category": "cyber", "likelihood": "4",
        "impact": "4", "residual_likelihood": "2", "residual_impact": "3",
        "treatment": "mitigate", "owner": "CISO"})
    assert response.status_code == 302
    assert "Web risk" in client.get("/risks").get_data(as_text=True)
    response = client.post("/tasks", data={"title": "Web task",
                                           "priority": "high"})
    assert response.status_code == 302
    assert "Web task" in client.get("/tasks").get_data(as_text=True)


def test_invalid_risk_via_web_shows_error(client):
    response = client.post("/risks", data={
        "title": "Bad residual", "likelihood": "1", "impact": "1",
        "residual_likelihood": "5", "residual_impact": "5"})
    assert response.status_code == 200
    assert "cannot exceed" in response.get_data(as_text=True)


def test_control_status_transition_via_web(client):
    # DEMO control A.5.19 is in_progress; find its id from the list page
    import frameworks as fw
    conn = dbmod.get_db()
    control = [c for c in fw.list_controls(conn) if c["code"] == "A.5.19"][0]
    conn.close()
    response = client.post(f"/controls/{control['id']}", data={
        "action": "status", "status": "partially_implemented"})
    assert response.status_code == 302
    body = client.get(f"/controls/{control['id']}").get_data(as_text=True)
    assert "partially_implemented" in body


def test_illegal_transition_via_web_shows_error(client):
    import frameworks as fw
    conn = dbmod.get_db()
    control = [c for c in fw.list_controls(conn) if c["code"] == "DE.CM"][0]
    conn.close()
    response = client.post(f"/controls/{control['id']}", data={
        "action": "status", "status": "implemented"})
    assert response.status_code == 200
    assert "cannot move control" in response.get_data(as_text=True)


def test_generate_tasks_via_web(client):
    before = client.get("/tasks").get_data(as_text=True).count("<tr")
    response = client.post("/tasks", data={"action": "generate"})
    assert response.status_code == 302
    after = client.get("/tasks").get_data(as_text=True).count("<tr")
    assert after > before


def test_load_demo_via_web(client):
    client.post("/tasks", data={"title": "Throwaway task"})
    response = client.post("/demo")
    assert response.status_code == 302
    body = client.get("/tasks").get_data(as_text=True)
    assert "Throwaway task" not in body
    assert "Roll out MFA" in body


def test_audit_assessment_via_web(client):
    import policies as pol
    conn = dbmod.get_db()
    audit = [a for a in pol.list_audits(conn)
             if a["status"] == "in_progress"][0]
    conn.close()
    import frameworks as fw
    conn = dbmod.get_db()
    control = [c for c in fw.list_controls(conn) if c["code"] == "CC7.2"][0]
    conn.close()
    response = client.post(f"/audits/{audit['id']}", data={
        "action": "assess", "control_id": str(control["id"]),
        "result": "partial", "assessor": "Tester", "notes": "via web"})
    assert response.status_code == 302
    body = client.get(f"/audits/{audit['id']}").get_data(as_text=True)
    assert "via web" in body


# --- CLI -------------------------------------------------------------------------

@pytest.fixture()
def cli_db(tmp_path):
    return str(tmp_path / "cli.db")


def run_cli(db_path, *argv):
    return cli.main(["--db", db_path, "--today", TODAY, *argv])


def test_cli_demo_and_dashboard(cli_db, capsys):
    assert run_cli(cli_db, "demo") == 0
    out = capsys.readouterr().out
    assert "controls=29" in out
    assert run_cli(cli_db, "dashboard") == 0
    out = capsys.readouterr().out
    assert "Posture score: 67.1/100 (grade C)" in out
    assert "ISO27001" in out


@pytest.mark.parametrize("command,needle", [
    ("frameworks", "ISO27001"), ("controls", "A.5.1"),
    ("policies", "Information Security Policy"),
    ("audits", "ISO 27001 internal audit"),
    ("evidence", "MFA enrolment report"),
    ("risks", "Ransomware"), ("tasks", "Roll out MFA"),
])
def test_cli_listings(cli_db, capsys, command, needle):
    run_cli(cli_db, "demo")
    capsys.readouterr()
    assert run_cli(cli_db, command) == 0
    assert needle in capsys.readouterr().out


def test_cli_add_commands(cli_db, capsys):
    assert run_cli(cli_db, "add-framework", "PCI", "PCI DSS") == 0
    assert run_cli(cli_db, "add-control", "PCI", "1.1", "Firewalls",
                   "--priority", "critical") == 0
    assert run_cli(cli_db, "add-policy", "New Policy") == 0
    assert run_cli(cli_db, "add-risk", "New Risk", "--likelihood", "4",
                   "--impact", "4", "--residual-likelihood", "2",
                   "--residual-impact", "2") == 0
    assert run_cli(cli_db, "add-task", "New Task") == 0
    out = capsys.readouterr().out
    assert "framework created" in out
    assert "residual 4 (low)" in out


def test_cli_add_control_unknown_framework(cli_db, capsys):
    assert run_cli(cli_db, "add-control", "NOPE", "1.1", "X") == 1
    assert "framework not found" in capsys.readouterr().err


def test_cli_generate_tasks_report_export(cli_db, capsys):
    run_cli(cli_db, "demo")
    capsys.readouterr()
    assert run_cli(cli_db, "generate-tasks") == 0
    assert "generated" in capsys.readouterr().out
    assert run_cli(cli_db, "report") == 0
    assert "# Governance, Risk & Compliance Report" in \
        capsys.readouterr().out
    assert run_cli(cli_db, "export", "risks") == 0
    assert capsys.readouterr().out.startswith("title,category,status")


def test_cli_duplicate_framework_errors(cli_db, capsys):
    run_cli(cli_db, "add-framework", "PCI", "PCI DSS")
    capsys.readouterr()
    assert run_cli(cli_db, "add-framework", "PCI", "Again") == 1
    assert "already exists" in capsys.readouterr().err
