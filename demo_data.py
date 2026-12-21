"""Clearly-labelled DEMO data for a fictional organisation.

Everything is invented sample data ("Atlas IT Services (DEMO)") so the
dashboard, scores and reports can be explored immediately. Dates are
offsets from the supplied `today` so overdue/expiring states stay
meaningful whenever the demo is loaded.
"""
from datetime import date, timedelta

import db as dbmod
import frameworks as fw
import policies as pol
import risks as rsk
import workflow as wf


def _d(today, offset):
    return (date.fromisoformat(today) + timedelta(days=offset)).isoformat()


# (framework code, name, version, owner)
FRAMEWORKS = [
    ("ISO27001", "ISO/IEC 27001 Information Security (DEMO)", "2022",
     "CISO Office"),
    ("NISTCSF", "NIST Cybersecurity Framework (DEMO)", "2.0", "CISO Office"),
    ("SOC2", "SOC 2 Trust Services Criteria (DEMO)", "2017", "Compliance"),
    ("GDPR", "GDPR Data Protection (DEMO)", "2016/679", "DPO"),
]

# code, framework, title, category, status, maturity, priority, owner,
# test_frequency, last_tested_offset, next_review_offset
CONTROLS = [
    ("A.5.1", "ISO27001", "Information security policies", "governance",
     "implemented", 4, "high", "CISO Office", "annual", -60, 300),
    ("A.5.15", "ISO27001", "Access control policy", "access_control",
     "implemented", 4, "critical", "IT Manager", "quarterly", -30, 60),
    ("A.5.17", "ISO27001", "Authentication information", "access_control",
     "partially_implemented", 3, "critical", "IT Manager", "quarterly",
     -45, 45),
    ("A.5.19", "ISO27001", "Supplier security", "supplier",
     "in_progress", 2, "high", "Procurement", "annual", -200, -10),
    ("A.5.24", "ISO27001", "Incident management planning",
     "incident_response", "implemented", 3, "high", "CISO Office",
     "semi_annual", -90, 90),
    ("A.6.3", "ISO27001", "Security awareness training", "governance",
     "partially_implemented", 2, "medium", "HR", "annual", -120, 240),
    ("A.7.2", "ISO27001", "Physical entry controls", "physical",
     "implemented", 4, "medium", "Facilities", "annual", -80, 280),
    ("A.8.2", "ISO27001", "Privileged access rights", "access_control",
     "partially_implemented", 2, "critical", "IT Manager", "monthly",
     -15, 15),
    ("A.8.5", "ISO27001", "Secure authentication", "access_control",
     "implemented", 4, "critical", "IT Manager", "quarterly", -20, 70),
    ("A.8.8", "ISO27001", "Technical vulnerability management",
     "operations", "in_progress", 2, "critical", "IT Manager", "monthly",
     -10, 20),
    ("A.8.13", "ISO27001", "Information backup", "operations",
     "implemented", 4, "high", "IT Manager", "quarterly", -25, 65),
    ("A.8.24", "ISO27001", "Use of cryptography", "cryptography",
     "partially_implemented", 3, "high", "CISO Office", "annual", -150, 210),
    ("GV.OC", "NISTCSF", "Organisational context understood", "governance",
     "implemented", 3, "medium", "CISO Office", "annual", -100, 260),
    ("ID.AM", "NISTCSF", "Asset management", "asset_management",
     "partially_implemented", 2, "high", "IT Manager", "quarterly",
     -40, 50),
    ("PR.AA", "NISTCSF", "Identity management and access control",
     "access_control", "implemented", 4, "critical", "IT Manager",
     "quarterly", -30, 60),
    ("PR.AT", "NISTCSF", "Awareness and training", "governance",
     "in_progress", 1, "medium", "HR", "annual", -300, -5),
    ("DE.CM", "NISTCSF", "Continuous monitoring", "operations",
     "not_started", 0, "high", "", "continuous", "", 30),
    ("RS.MA", "NISTCSF", "Incident management", "incident_response",
     "implemented", 3, "high", "CISO Office", "semi_annual", -70, 110),
    ("CC6.1", "SOC2", "Logical access security", "access_control",
     "implemented", 4, "critical", "Compliance", "quarterly", -35, 55),
    ("CC6.6", "SOC2", "Boundary protection", "operations",
     "partially_implemented", 3, "high", "IT Manager", "quarterly",
     -50, 40),
    ("CC7.2", "SOC2", "System operations monitoring", "operations",
     "in_progress", 2, "high", "IT Manager", "monthly", -12, 18),
    ("CC8.1", "SOC2", "Change management", "operations",
     "implemented", 3, "medium", "Engineering", "quarterly", -28, 62),
    ("A1.2", "SOC2", "Availability commitments", "operations",
     "not_applicable", 0, "low", "Compliance", "annual", "", ""),
    ("Art.5", "GDPR", "Principles of processing", "privacy",
     "implemented", 4, "high", "DPO", "annual", -90, 270),
    ("Art.25", "GDPR", "Data protection by design", "privacy",
     "partially_implemented", 2, "high", "DPO", "annual", -180, 180),
    ("Art.30", "GDPR", "Records of processing", "privacy",
     "implemented", 3, "medium", "DPO", "semi_annual", -60, 120),
    ("Art.32", "GDPR", "Security of processing", "privacy",
     "partially_implemented", 3, "critical", "DPO", "quarterly", -44, 46),
    ("Art.33", "GDPR", "Breach notification", "incident_response",
     "implemented", 3, "high", "DPO", "annual", -110, 250),
    ("Art.35", "GDPR", "Data protection impact assessment", "privacy",
     "not_started", 0, "medium", "DPO", "annual", "", 90),
]

# title, category, status, version, owner, effective_offset, review_offset
POLICIES = [
    ("Information Security Policy (DEMO)", "security", "published", "3.2",
     "CISO Office", -300, 65),
    ("Access Control Policy (DEMO)", "security", "published", "2.1",
     "IT Manager", -200, -15),
    ("Acceptable Use Policy (DEMO)", "acceptable_use", "published", "1.4",
     "HR", -150, 215),
    ("Incident Response Policy (DEMO)", "incident_response", "approved",
     "2.0", "CISO Office", -30, 335),
    ("Data Retention Policy (DEMO)", "data", "in_review", "1.0", "DPO",
     "", 60),
    ("Supplier Security Policy (DEMO)", "security", "draft", "0.3",
     "Procurement", "", 90),
    ("Privacy Policy (DEMO)", "privacy", "published", "4.0", "DPO",
     -400, 20),
    ("Remote Working Policy (DEMO)", "operations", "published", "1.2",
     "HR", -500, -40),
    ("Legacy Password Policy (DEMO)", "security", "retired", "1.0",
     "IT Manager", -900, -500),
]

# title, category, likelihood, impact, residual_l, residual_i, status,
# treatment, owner, review_offset
RISKS = [
    ("Ransomware disrupts operations (DEMO)", "cyber", 4, 5, 2, 5,
     "mitigating", "mitigate", "CISO Office", 30),
    ("Phishing leads to account takeover (DEMO)", "cyber", 5, 4, 3, 4,
     "mitigating", "mitigate", "IT Manager", 15),
    ("Personal data breach / GDPR fine (DEMO)", "privacy", 3, 5, 2, 4,
     "monitored", "mitigate", "DPO", 45),
    ("Key supplier outage (DEMO)", "third_party", 3, 4, 3, 3,
     "open", "transfer", "Procurement", -5),
    ("Insider misuse of privileged access (DEMO)", "cyber", 3, 4, 2, 3,
     "mitigating", "mitigate", "IT Manager", 60),
    ("Loss of ISO 27001 certification (DEMO)", "compliance", 2, 4, 1, 4,
     "monitored", "mitigate", "Compliance", 90),
    ("Unpatched internet-facing service exploited (DEMO)", "cyber", 4, 4,
     3, 3, "open", "mitigate", "IT Manager", 10),
    ("Office break-in / device theft (DEMO)", "operational", 2, 3, 1, 3,
     "accepted", "accept", "Facilities", 180),
    ("Backup restore failure (DEMO)", "operational", 2, 5, 1, 4,
     "monitored", "mitigate", "IT Manager", 75),
    ("Former employee access not revoked (DEMO)", "operational", 3, 3, 2, 2,
     "mitigating", "mitigate", "HR", 20),
    ("Legacy system end-of-life (DEMO)", "operational", 4, 3, 4, 2,
     "open", "avoid", "Engineering", 40),
    ("Old marketing data retained too long (DEMO)", "privacy", 3, 2, 1, 2,
     "closed", "mitigate", "DPO", -30),
]

# control code -> [(risk title prefix, effectiveness), ...]
LINKS = [
    ("A.8.13", "Ransomware", "high"), ("A.5.24", "Ransomware", "medium"),
    ("A.6.3", "Phishing", "medium"), ("A.8.5", "Phishing", "high"),
    ("Art.32", "Personal data breach", "high"),
    ("Art.33", "Personal data breach", "medium"),
    ("A.5.19", "Key supplier", "medium"),
    ("A.8.2", "Insider misuse", "high"),
    ("A.5.1", "Loss of ISO", "medium"),
    ("A.8.8", "Unpatched", "high"), ("CC6.6", "Unpatched", "medium"),
    ("A.7.2", "Office break-in", "high"),
    ("A.8.13", "Backup restore", "high"),
    ("A.5.15", "Former employee", "high"),
    ("ID.AM", "Legacy system", "medium"),
    ("Art.30", "Old marketing", "medium"),
    ("DE.CM", "Ransomware", "low"), ("CC7.2", "Insider misuse", "medium"),
]

# title, control code, type, collected_offset, expiry_offset, owner
EVIDENCE = [
    ("MFA enrolment report (DEMO)", "A.8.5", "report", -20, 70, "IT Manager"),
    ("Access review Q4 sign-off (DEMO)", "A.5.15", "document", -30, 60,
     "IT Manager"),
    ("Backup restore test log (DEMO)", "A.8.13", "log", -25, 65, "IT Manager"),
    ("Incident response tabletop notes (DEMO)", "A.5.24", "document", -90,
     90, "CISO Office"),
    ("Security policy approval minutes (DEMO)", "A.5.1", "document", -60,
     300, "CISO Office"),
    ("Badge reader maintenance record (DEMO)", "A.7.2", "ticket", -80, 280,
     "Facilities"),
    ("Training completion export (DEMO)", "A.6.3", "report", -120, -10, "HR"),
    ("Privileged account inventory (DEMO)", "A.8.2", "document", -15, 15,
     "IT Manager"),
    ("Encryption standards review (DEMO)", "A.8.24", "document", -150, 210,
     "CISO Office"),
    ("Asset register export (DEMO)", "ID.AM", "report", -40, 50, "IT Manager"),
    ("SOC 2 access matrix (DEMO)", "CC6.1", "document", -35, 55, "Compliance"),
    ("Change tickets sample (DEMO)", "CC8.1", "ticket", -28, 62, "Engineering"),
    ("RoPA register (DEMO)", "Art.30", "document", -60, 120, "DPO"),
    ("Breach notification procedure test (DEMO)", "Art.33", "report", -110,
     250, "DPO"),
    ("Old firewall ruleset export (DEMO)", "CC6.6", "configuration", -400,
     -200, "IT Manager"),
    ("Supplier questionnaire template (DEMO)", "A.5.19", "document", -200,
     20, "Procurement"),
]


def load_demo(conn, today):
    """Replace all data with the DEMO dataset. Returns a summary dict."""
    dbmod.clear_all(conn)
    framework_ids = {}
    for code, name, version, owner in FRAMEWORKS:
        framework_ids[code] = fw.create_framework(
            conn, code, name, version=version,
            description="DEMO framework for a fictional organisation.",
            owner=owner)
    control_ids = {}
    for (code, fw_code, title, category, status, maturity, priority,
         owner, freq, last_off, next_off) in CONTROLS:
        control_ids[code] = fw.create_control(
            conn, framework_ids[fw_code], code, title, category=category,
            description=f"DEMO control: {title}.",
            implementation_status=status, maturity=maturity,
            priority=priority, owner=owner, test_frequency=freq,
            last_tested_date=_d(today, last_off) if last_off != "" else "",
            next_review_date=_d(today, next_off) if next_off != "" else "")
    policy_ids = {}
    for title, category, status, version, owner, eff_off, rev_off in POLICIES:
        policy_ids[title] = pol.create_policy(
            conn, title, category=category, status=status, version=version,
            owner=owner,
            effective_date=_d(today, eff_off) if eff_off != "" else "",
            review_date=_d(today, rev_off),
            summary="DEMO policy summary.")
    risk_ids = {}
    for (title, category, like, impact, r_like, r_impact, status,
         treatment, owner, rev_off) in RISKS:
        risk_ids[title] = rsk.create_risk(
            conn, title, category=category,
            description="DEMO risk for a fictional organisation.",
            likelihood=like, impact=impact, residual_likelihood=r_like,
            residual_impact=r_impact, status=status, treatment=treatment,
            owner=owner, review_date=_d(today, rev_off))

    def risk_by_prefix(prefix):
        for title, rid in risk_ids.items():
            if title.startswith(prefix):
                return rid
        raise KeyError(prefix)

    for code, prefix, effectiveness in LINKS:
        rsk.link_control_risk(conn, control_ids[code],
                              risk_by_prefix(prefix), effectiveness)

    audit_iso = pol.create_audit(
        conn, "ISO 27001 internal audit (DEMO)",
        framework_id=framework_ids["ISO27001"], audit_type="internal",
        status="completed", auditor="Internal Audit (DEMO)",
        start_date=_d(today, -75), end_date=_d(today, -60),
        scope="DEMO scope: Annex A controls sample.",
        conclusion="Mostly compliant; supplier and vulnerability "
                   "management need work.")
    for code, result in [("A.5.1", "compliant"), ("A.5.15", "compliant"),
                         ("A.5.17", "partial"), ("A.5.19", "non_compliant"),
                         ("A.5.24", "compliant"), ("A.6.3", "partial"),
                         ("A.8.2", "partial"), ("A.8.5", "compliant"),
                         ("A.8.8", "non_compliant"), ("A.8.13", "compliant")]:
        pol.record_assessment(conn, audit_iso, control_ids[code],
                              result=result, assessor="Internal Audit (DEMO)",
                              assessed_date=_d(today, -65),
                              notes="DEMO assessment note.")
    audit_soc = pol.create_audit(
        conn, "SOC 2 readiness assessment (DEMO)",
        framework_id=framework_ids["SOC2"], audit_type="self_assessment",
        status="in_progress", auditor="Compliance (DEMO)",
        start_date=_d(today, -14), scope="DEMO scope: CC6/CC7/CC8.")
    for code, result in [("CC6.1", "compliant"), ("CC6.6", "partial"),
                         ("CC7.2", "not_tested"), ("CC8.1", "compliant")]:
        pol.record_assessment(conn, audit_soc, control_ids[code],
                              result=result, assessor="Compliance (DEMO)",
                              assessed_date=_d(today, -7))
    audit_gdpr = pol.create_audit(
        conn, "GDPR annual review (DEMO)",
        framework_id=framework_ids["GDPR"], audit_type="internal",
        status="planned", auditor="DPO (DEMO)",
        start_date=_d(today, 21), scope="DEMO scope: Articles 5/25/30/32.")
    audit_ext = pol.create_audit(
        conn, "External penetration-test follow-up (DEMO)",
        audit_type="external", status="completed",
        auditor="External assessor (DEMO)", start_date=_d(today, -180),
        end_date=_d(today, -170), scope="DEMO scope: retest of findings.",
        conclusion="All retested items closed.")

    for title, code, ev_type, col_off, exp_off, owner in EVIDENCE:
        status = "superseded" if "Old firewall" in title else "current"
        pol.create_evidence(
            conn, title, control_id=control_ids[code],
            audit_id=audit_iso if code.startswith("A.") else None,
            evidence_type=ev_type, reference="DEMO-REF",
            collected_date=_d(today, col_off),
            expiry_date=_d(today, exp_off), owner=owner, status=status)

    wf.create_task(conn, "Roll out MFA to remaining admins (DEMO)",
                   source_type="control", source_id=control_ids["A.5.17"],
                   priority="critical", assignee="IT Manager",
                   due_date=_d(today, 5))
    wf.create_task(conn, "Complete supplier security reviews (DEMO)",
                   source_type="control", source_id=control_ids["A.5.19"],
                   priority="high", assignee="Procurement",
                   due_date=_d(today, -6), status="in_progress")
    wf.create_task(conn, "Patch internet-facing services (DEMO)",
                   source_type="risk",
                   source_id=risk_by_prefix("Unpatched"),
                   priority="high", assignee="IT Manager",
                   due_date=_d(today, -2))
    wf.create_task(conn, "Refresh security awareness training (DEMO)",
                   source_type="control", source_id=control_ids["A.6.3"],
                   priority="medium", assignee="HR",
                   due_date=_d(today, 25))
    wf.create_task(conn, "Review Access Control Policy (DEMO)",
                   source_type="policy",
                   source_id=policy_ids["Access Control Policy (DEMO)"],
                   priority="high", assignee="IT Manager",
                   due_date=_d(today, 10))
    wf.create_task(conn, "DPIA for new CRM (DEMO)", source_type="control",
                   source_id=control_ids["Art.35"], priority="medium",
                   assignee="DPO", due_date=_d(today, 40))
    done = wf.create_task(conn, "Close legacy marketing data deletion (DEMO)",
                          source_type="risk",
                          source_id=risk_by_prefix("Old marketing"),
                          priority="low", assignee="DPO",
                          due_date=_d(today, -35))
    wf.set_task_status(conn, done, "done", today=_d(today, -30))
    cancelled = wf.create_task(conn, "Duplicate asset register cleanup (DEMO)",
                               priority="low", assignee="IT Manager",
                               due_date=_d(today, -20))
    wf.set_task_status(conn, cancelled, "cancelled", today=_d(today, -18))

    dbmod.audit(conn, "demo.load", "DEMO data loaded (Atlas IT Services)")
    return {"frameworks": len(FRAMEWORKS), "controls": len(CONTROLS),
            "policies": len(POLICIES), "risks": len(RISKS),
            "links": len(LINKS), "evidence": len(EVIDENCE),
            "audits": 4, "assessments": 14, "tasks": 8}
