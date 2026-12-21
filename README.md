# Governance, Risk & Compliance Platform

A defensive, offline GRC platform for **your own organisation**:
compliance frameworks and controls (ISO 27001, NIST CSF, SOC 2, GDPR…),
policies with a review lifecycle, audits with per-control assessments,
evidence records with expiry tracking, a risk register with inherent
and residual scoring, control-to-risk links, compliance and **posture
scores (0–100)**, remediation tasks generated from your gaps, a
dashboard, and Markdown/CSV reports.

> ⚠️ **Legal warning — for your own organisation only.** This tool is a
> manual record-keeping system for governance, risk and compliance data
> that you type in yourself (or the clearly-labelled DEMO data). It
> contains **no scanning or attack code**: it never probes, scans or
> contacts any system, and there is no network code in the project at
> all. Use it to manage your own compliance programme — never to
> catalogue or assess organisations you do not own or are not
> explicitly authorised to assess.

![KADIM Mohamed signature](static/signature.svg)

By **KADIM Mohamed**.

## Why

Compliance usually lives in spreadsheets that nobody trusts: controls
with no owner, evidence that expired months ago, policies past their
review date, audit findings with no follow-up task, and risks scored
once and forgotten. This platform puts all of it in one place with
owners, dates and scores:

- **Frameworks & controls** — any framework (code, name, version,
  owner), controls with category, implementation status
  (not started → in progress → partially implemented → implemented,
  or not applicable), maturity 0–5, priority, owner, test frequency
  and next-review date. Status changes follow a validated state
  machine; implementing a control stamps its last-tested date.
- **Policies** — draft → in review → approved → published → retired
  lifecycle, version, owner, effective and review dates, with
  overdue-review flagging.
- **Audits & assessments** — internal / external / self-assessment
  audits linked to a framework, per-control results
  (compliant / partial / non-compliant / not tested), pass rates and
  conclusions.
- **Evidence** — documents, reports, logs, tickets… linked to controls
  (and audits), with collected/expiry dates and
  current / expiring-soon / expired / superseded states, plus a list
  of implemented controls that have no current evidence.
- **Risk register** — likelihood × impact scoring (1–25) for inherent
  and residual risk, level bands (low / medium / high / critical),
  treatment (mitigate / transfer / accept / avoid), status workflow
  (accepting a risk requires treatment = accept), a 5×5 residual
  heatmap, and **control-to-risk links** with effectiveness ratings.
- **Scoring** — priority-weighted compliance per framework and overall
  (critical ×4 … low ×1; implemented 100, partial 50, in progress 25),
  policy health (overdue reviews halve credit), evidence freshness,
  risk health, and a posture score:
  `0.60·compliance + 0.15·policy + 0.10·evidence + 0.15·risk health
  − overdue-task penalty` (2 pts each, capped at 10), graded A–F.
- **Remediation tasks** — manual tasks plus one-click generation from
  gaps: unimplemented high/critical controls, implemented controls
  without evidence, non-compliant/partial audit findings, overdue
  policy reviews, expired evidence and high residual risks.
  Generation is idempotent and due dates follow priority
  (critical 7 days … low 90 days).
- **Dashboard & posture pages** — headline scores, framework table,
  top residual risks, overdue tasks, expiring evidence, and gap lists
  (controls due for review, unowned controls, risks without controls…).
- **Reports** — Markdown report plus CSV exports (frameworks,
  controls, policies, audits, assessments, evidence, risks, tasks),
  from the web UI or the CLI.
- **Audit log** — every create/update/transition/delete is recorded.

Everything is stored locally in SQLite (`grc.db`, override with the
`GRC_DB` environment variable or `--db`). No network calls, no real
secrets, no credentials anywhere in the schema.

## Quick start

```bash
pip install -r requirements.txt
python3 app.py            # web UI on http://127.0.0.1:3131
```

On first run the DEMO data is seeded automatically (or click
**Load DEMO data** any time to reset): a fictional organisation with
4 frameworks (ISO 27001, NIST CSF, SOC 2, GDPR), 29 controls,
9 policies, 4 audits with 14 assessments, 16 evidence records,
12 risks with 18 control-to-risk links and 8 tasks —
posture score **67.1/100 (grade C)**, compliance 68.2%.

## CLI

```bash
python3 cli.py demo                      # load DEMO data (replaces all)
python3 cli.py dashboard                 # posture + counts + framework scores
python3 cli.py frameworks                # frameworks with compliance
python3 cli.py controls --status implemented
python3 cli.py policies                  # OVERDUE-REVIEW flagged
python3 cli.py audits                    # pass rates
python3 cli.py evidence                  # freshness states
python3 cli.py risks --open              # inherent/residual scores
python3 cli.py tasks --open              # OVERDUE flagged
python3 cli.py add-framework PCI "PCI DSS" --version 4.0
python3 cli.py add-control PCI 1.1 "Firewalls" --priority critical
python3 cli.py add-policy "New Policy" --owner CISO
python3 cli.py add-risk "New Risk" --likelihood 4 --impact 4
python3 cli.py add-task "New Task" --priority high
python3 cli.py generate-tasks            # tasks from current gaps
python3 cli.py report > report.md        # Markdown report
python3 cli.py export risks > risks.csv
python3 cli.py --db /path/to.db dashboard
```

## Web UI (port 3131)

- **Dashboard** — posture, compliance/policy/evidence/risk scores,
  framework table, top risks, overdue tasks, expiring evidence.
- **Frameworks** — scores per framework; detail page with its controls
  and audits.
- **Controls** — search/filter, add; detail page with status
  transitions, linked risks and evidence.
- **Policies** — lifecycle status, overdue-review highlighting;
  detail page with transitions.
- **Audits** — pass rates; detail page to record assessments and
  complete audits with a conclusion.
- **Evidence** — freshness states, controls missing evidence, add form.
- **Risks** — 5×5 residual heatmap and register; detail page with
  mitigating controls and status transitions.
- **Tasks** — generate-from-gaps button, overdue highlighting,
  transitions.
- **Posture** — score composition and every gap list.
- **Reports** — Markdown preview and downloads (Markdown + 8 CSVs).
- **History** — the audit log.

## Project layout

```
app.py          Flask web UI (port 3131)
cli.py          command-line interface
db.py           SQLite schema + audit log
validation.py   shared input validation
frameworks.py   frameworks & controls (+ control state machine)
policies.py     policies, audits/assessments, evidence
risks.py        risk register, scoring, control-to-risk links
workflow.py     remediation tasks, overdue logic, gap task generation
scoring.py      compliance, policy/evidence/risk health, posture
reports.py      Markdown report + CSV exports
demo_data.py    fictional DEMO dataset
templates/      Jinja templates
static/         style.css + signature.svg
tests/          pytest suite (265 tests)
```

## Tests

```bash
pip install -r requirements-dev.txt
python3 -m pytest tests/ -q
```

The suite covers framework/control/policy/audit/evidence/risk/task
CRUD and validation, every status state machine (valid and invalid
transitions), assessment pass rates, evidence freshness states, risk
scoring bands and heatmap, compliance/posture math, gap-driven task
generation and its idempotency, report and CSV content, all Flask
routes and form posts, and the CLI.

## License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 KADIM Mohamed.
