"""Render an ApplicationReport as one self-contained HTML page (embedded CSS, no JavaScript)."""
import html
import json
import sys
from pathlib import Path

import config
import mock
import runtime
import schemas

BAND_LABELS = {"strong": "Strong fit", "good": "Good fit", "stretch": "Stretch", "growth": "Growth target"}
VERDICT_LABELS = {"green": "Green: no real concern", "yellow": "Yellow: verify before applying",
                  "red": "Red: do not apply or share details"}
SECTIONS = ["1. Legitimacy Assessment", "2. Fit Assessment", "3. Resume Adaptation",
            "4. Cover Letter Guidance", "5. Interview Prep"]

CSS = """
:root{--bg:#f6f7f9;--card:#fff;--text:#1d2430;--muted:#5d6878;--line:#dde2ea;--zebra:#f3f5f8;
--accent:#2457c5;--green:#1a7f4b;--green-bg:#e3f5ea;--yellow:#8a5a00;--yellow-bg:#fff2d1;
--red:#b3261e;--red-bg:#fde7e5;--grey-bg:#e8ebf0;--quote:#eef3fd}
@media (prefers-color-scheme:dark){:root{--bg:#12151b;--card:#1b2029;--text:#e6e9ef;--muted:#9aa4b5;--line:#2d3542;
--zebra:#202632;--accent:#7ea6ff;--green:#5fd39a;--green-bg:#12301f;--yellow:#f2c260;--yellow-bg:#3a2d0c;
--red:#ff8f87;--red-bg:#3d1613;--grey-bg:#2a313d;--quote:#1d2740}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);line-height:1.55;
font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif}
main{max-width:960px;margin:0 auto;padding:24px 20px 48px}
h1{font-size:1.9rem;margin:0 0 4px}
h2{font-size:1.35rem;margin:0 0 14px;padding-bottom:8px;border-bottom:2px solid var(--line)}
h3{font-size:1.05rem;margin:22px 0 8px}
p{margin:8px 0}
a{color:var(--accent)}
section,header.top{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:22px 24px;margin:18px 0}
.sub{color:var(--muted);margin:0 0 12px;font-size:1.05rem}
.meta{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px 24px;margin:14px 0 0}
.meta div{font-size:.92rem}.meta b{display:block;color:var(--muted);font-weight:600;font-size:.78rem;
text-transform:uppercase;letter-spacing:.04em}
.banner{background:var(--red);color:#fff;padding:18px 22px;border-radius:10px;margin:18px 0 0;font-size:1.05rem}
.banner strong{display:block;font-size:1.25rem;margin-bottom:6px}
.callout{background:var(--yellow-bg);color:var(--yellow);border-left:5px solid var(--yellow);padding:12px 16px;
border-radius:6px;margin:0 0 16px}
.muted{color:var(--muted)}
.unavailable{background:var(--grey-bg);color:var(--muted);padding:12px 16px;border-radius:6px}
.pill{display:inline-block;padding:2px 10px;border-radius:999px;font-size:.82rem;font-weight:600;white-space:nowrap}
.green,.met{background:var(--green-bg);color:var(--green)}
.yellow,.partial{background:var(--yellow-bg);color:var(--yellow)}
.red,.missing{background:var(--red-bg);color:var(--red)}
.unassessed,.tag{background:var(--grey-bg);color:var(--muted)}
.verdict{font-size:1.1rem;padding:5px 16px}
table{width:100%;border-collapse:collapse;font-size:.92rem;margin:8px 0 4px}
th,td{text-align:left;vertical-align:top;padding:8px 10px;border-bottom:1px solid var(--line)}
th{font-size:.78rem;text-transform:uppercase;letter-spacing:.04em;color:var(--muted)}
tbody tr:nth-child(even){background:var(--zebra)}
.num{text-align:right;white-space:nowrap}
code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.85em;word-break:break-word}
blockquote{margin:8px 0;padding:10px 14px;background:var(--quote);border-left:4px solid var(--accent);border-radius:4px}
.score{display:flex;align-items:baseline;gap:16px;flex-wrap:wrap}
.score .big{font-size:3.4rem;font-weight:700;line-height:1}
.score .label{font-size:1.3rem;font-weight:600}
.bar{height:14px;background:var(--grey-bg);border-radius:7px;overflow:hidden;margin:12px 0}
.bar span{display:block;height:100%;background:var(--accent)}
.item{border:1px solid var(--line);border-radius:8px;padding:12px 16px;margin:12px 0}
.item p:first-child{margin-top:0}.item p:last-child{margin-bottom:0}
ul{padding-left:22px}li{margin:4px 0}
ul.todo{list-style:none;padding-left:4px}
details{margin-top:18px}summary{cursor:pointer;font-weight:600}
footer{color:var(--muted);font-size:.88rem;padding:8px 4px}
@media print{body{background:#fff;color:#000;font-size:11pt}main{max-width:none;padding:0}
section,header.top{border:1px solid #bbb;break-inside:auto;padding:14px 16px}
h2,h3,.item,tr{break-after:avoid;break-inside:avoid}details>*{display:block}
.banner,.pill,.bar span{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
""".strip()


def e(value):
    return html.escape("" if value is None else str(value))


def link(url, text=None):
    """An anchor only for http(s) URLs; anything else is shown as plain text."""
    if url and str(url).strip().lower().startswith(("http://", "https://")):
        return f'<a href="{e(url)}" rel="noopener noreferrer">{e(text or url)}</a>'
    return e(text or url)


def pill(kind, text):
    return f'<span class="pill {e(kind)}">{e(text)}</span>'


def table(headers, rows, num_cols=()):
    """rows hold already-escaped HTML cells."""
    head = "".join(f"<th>{e(h)}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f'<td class="num">{c}</td>' if i in num_cols else f"<td>{c}</td>" for i, c in enumerate(r)) + "</tr>"
        for r in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def ul(items):
    return "<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>" if items else ""


def unavailable(report, keywords, what):
    """Muted box with the first matching warning, else a generic reason."""
    for w in report.warnings:
        if any(k in w.lower() for k in keywords):
            return f'<p class="unavailable">Unavailable: {e(w)}</p>'
    return f'<p class="unavailable">Unavailable: {e(what)} not generated in this run.</p>'


def money(n):
    return f"{n:,.0f}" if float(n).is_integer() else f"{n:,.2f}"


def salary_text(s):
    if s is None or (s.min_amount is None and s.max_amount is None):
        return "not listed"
    lo, hi = s.min_amount, s.max_amount
    amount = money(lo if hi is None else hi) if lo is None or lo == hi else f"{money(lo)} - {money(hi)}"
    text = f"{amount} {s.currency or ''}".strip()
    if s.period != "not_listed":
        text += f" per {s.period}"
    if s.source == "job_board_estimate":
        text += " (job board estimate)"
    return text


def header(report):
    rec = report.posting
    p, age = rec.posting, rec.age
    if age.posting_age_days is None:
        age_text = "not listed"
    else:
        unit = "day" if age.posting_age_days == 1 else "days"
        age_text = f"{age.posting_age_days} {unit} ({age.basis.replace('_', ' ')})"
    fields = [
        ("Company", p.company or "not listed"), ("Location", p.location or "not listed"),
        ("Remote status", p.remote_status.replace("_", " ")), ("Term", p.term or "not listed"),
        ("Posting age", age_text), ("Salary", salary_text(p.salary)),
        ("Captured", rec.source.capture_date.isoformat()), ("Source file", rec.source.file_name),
    ]
    cells = "".join(f"<div><b>{e(k)}</b>{e(v)}</div>" for k, v in fields)
    return (f'<header class="top"><h1>{e(p.title)}</h1><p class="sub">Application report</p>'
            f'<div class="meta">{cells}</div></header>')


def banner(report):
    leg = report.legitimacy
    if not (leg and leg.final_verdict == "red"):
        return ""
    rec = leg.assessment.recommendation if leg.assessment else ""
    return ('<div class="banner" role="alert"><strong>Warning: this posting shows multiple signs of fraud.</strong>'
            "Do not submit your SIN, banking details, ID or any payment."
            + (f"<br>{e(rec)}" if rec else "") + "</div>")


def legitimacy(report):
    leg = report.legitimacy
    out = [f"<section><h2>{SECTIONS[0]}</h2>"]
    a = leg.assessment if leg else None
    if leg is None or a is None:
        reason = (leg.error if leg else None) or next(
            (w for w in report.warnings if "legitimacy" in w.lower()), "not generated in this run")
        out.append(f'<p class="unavailable">Unavailable: {e(reason)}</p>')
        if leg:
            out.append(f"<p>Rule-based verdict: {pill(leg.final_verdict, leg.final_verdict)}</p>")
    else:
        if leg.final_verdict == "yellow":
            out.append('<div class="callout"><strong>Proceed with caution.</strong> '
                       "Verify this employer independently before sharing personal details.</div>")
        out.append(f'<p>{pill(leg.final_verdict, VERDICT_LABELS[leg.final_verdict])} '
                   f'<span class="muted">confidence: {e(a.confidence)}</span></p>')
        if leg.final_verdict != a.verdict:
            out.append(f'<p class="muted">The model said {e(a.verdict)}; the rules below raised it to {e(leg.final_verdict)}.</p>')
        out.append(f"<p>{e(a.summary)}</p><p><strong>Recommendation:</strong> {e(a.recommendation)}</p>")
        if a.signals:
            rows = [[pill(s.type, "Red flag" if s.type == "red" else "Green"), e(s.severity), e(s.category.replace("_", " ")),
                     e(s.finding), f"<q>{e(s.evidence)}</q>",
                     link(s.source_url, s.source.replace("_", " ")) if s.source_url else e(s.source.replace("_", " "))]
                    for s in a.signals]
            out.append("<h3>Signals</h3>" + table(["Type", "Severity", "Category", "Finding", "Evidence", "Source"], rows))
    if leg and leg.rule_escalations:
        out.append("<h3>Rules applied</h3>" + ul(e(r) for r in leg.rule_escalations))
    if a and a.checks_not_completed:
        out.append("<h3>Checks not completed</h3>" + ul(e(c) for c in a.checks_not_completed))
    if a and a.safe_next_steps:
        out.append("<h3>Safe next steps</h3>" + ul(e(s) for s in a.safe_next_steps))
    if leg:
        out.append(checked(leg))
    out.append("</section>")
    return "".join(out)


def checked(leg):
    parts = ["<details><summary>What was checked</summary>"]
    if leg.domains:
        parts.append("<h3>Domains</h3>" + table(["Domain", "Label", "Seen in"],
                     [[f"<code>{e(d.domain)}</code>", e(d.label.replace("_", " ")), e(d.seen_in)] for d in leg.domains]))
    if leg.salary_check:
        parts.append(f"<h3>Salary check</h3><p>{e(leg.salary_check)}</p>")
    if leg.prechecks:
        parts.append("<h3>Prechecks</h3>" + ul(e(p) for p in leg.prechecks))
    if leg.tool_calls:
        parts.append("<h3>Tool calls</h3>" + table(["Tool", "Arguments", "Result"],
                     [[e(t.name), f"<code>{e(json.dumps(t.arguments, ensure_ascii=False))}</code>", e(t.summary)]
                      for t in leg.tool_calls]))
    if len(parts) == 1:
        parts.append('<p class="muted">No checks recorded.</p>')
    parts.append("</details>")
    return "".join(parts)


def fit_section(report):
    out = [f"<section><h2>{SECTIONS[1]}</h2>"]
    fit, advice = report.fit, report.advice
    if fit is None:
        out.append(unavailable(report, ("fit",), "fit assessment"))
    else:
        score = max(0, min(100, fit.score))
        out.append(f'<div class="score"><span class="big">{score}%</span>'
                   f'<span class="label">{e(BAND_LABELS.get(fit.band, fit.band))}</span></div>'
                   f'<div class="bar" role="img" aria-label="Fit score {score}%"><span style="width:{score}%"></span></div>'
                   f"<p>{e(fit.band_message)}</p><p>{e(fit.summary)}</p>")
        if fit.breakdown:
            rows = []
            for kind, b in fit.breakdown.items():
                rows.append([e(kind.replace("_", " "))] + [e(f"{b.get(k, 0):g}") for k in ("met", "partial", "missing", "earned", "possible")])
            out.append("<h3>Breakdown</h3>" + table(["Kind", "Met", "Partial", "Missing", "Earned", "Possible"], rows,
                                                     num_cols=range(1, 6)))
        if fit.rows:
            rows = [[e(r.requirement.text), e(r.requirement.kind.replace("_", " ")), pill(r.status, r.status),
                     e(r.resume_evidence or "none"), e(r.note)] for r in fit.rows]
            out.append("<h3>Requirements</h3>" + table(["Requirement", "Kind", "Status", "Resume evidence", "Note"], rows))
        if fit.transferable_strengths:
            out.append("<h3>Transferable strengths</h3>" + ul(e(s) for s in fit.transferable_strengths))
    if advice:
        out.append(f"<h3>How to position yourself</h3><p>{e(advice.fit_narrative)}</p>")
    if fit:
        weights = ul(f"{e(k.replace('_', ' '))}: weight {e(v)}" for k, v in config.FIT_WEIGHTS.items())
        credit = ", ".join(f"{k} = {v}" for k, v in config.FIT_CREDIT.items())
        bands = ul(f"{e(label)} ({e(low)}% and up): {e(msg)}" for low, label, msg in config.FIT_BANDS)
        out.append("<details><summary>How this score was calculated</summary>"
                   "<p>Each requirement earns its weight times a credit for how well the resume shows it. "
                   "<strong>score = round(100 &times; earned / possible)</strong>.</p>"
                   f"<h3>Weights</h3>{weights}"
                   f"<p>Preferred skills together are capped at {e(config.FIT_PREFERRED_CAP)} of the possible total.</p>"
                   f"<p>Credit: {e(credit)}.</p><h3>Bands</h3>{bands}</details>")
    out.append("</section>")
    return "".join(out)


def resume_section(report):
    out = [f"<section><h2>{SECTIONS[2]}</h2>"]
    adv = report.advice
    if adv is None:
        out.append(unavailable(report, ("advice", "advis"), "advice"))
    elif not adv.resume_adaptation:
        out.append('<p class="muted">No resume changes suggested.</p>')
    else:
        order = ["summary", "skills", "experience", "projects", "education", "other"]
        for sec in order:
            edits = [x for x in adv.resume_adaptation if x.section == sec]
            if not edits:
                continue
            out.append(f"<h3>{e(sec.capitalize())}</h3>")
            for x in edits:
                out.append(f'<div class="item"><p><strong>{e(x.change)}</strong></p><p class="muted">Why: {e(x.reason)}</p>'
                           + (f"<blockquote>{e(x.example_wording)}</blockquote>" if x.example_wording else "") + "</div>")
    out.append("</section>")
    return "".join(out)


def cover_section(report):
    out = [f"<section><h2>{SECTIONS[3]}</h2>"]
    adv = report.advice
    if adv is None:
        out.append(unavailable(report, ("advice", "advis"), "advice"))
    else:
        c = adv.cover_letter
        out.append(f"<h3>Opening hook</h3><blockquote>{e(c.opening_hook)}</blockquote>")
        if c.emphasize:
            out.append("<h3>What to emphasize</h3>" + "".join(
                f'<div class="item"><p><strong>{e(p.point)}</strong></p><p class="muted">Evidence: {e(p.supporting_evidence)}</p></div>'
                for p in c.emphasize))
        if c.address_gaps:
            out.append("<h3>Addressing gaps</h3>" + table(["Gap", "How to frame it"],
                       [[e(g.gap), e(g.framing)] for g in c.address_gaps]))
        if c.company_angles:
            out.append("<h3>Company angles</h3>" + ul(
                e(a.angle) + (f' <span class="muted">(source: {link(a.source)})</span>' if a.source else "")
                for a in c.company_angles))
        out.append(f"<h3>Tone</h3><p>{e(c.tone_notes)}</p>")
    out.append("</section>")
    return "".join(out)


def interview_section(report):
    out = [f"<section><h2>{SECTIONS[4]}</h2>"]
    adv = report.advice
    if adv is None:
        out.append(unavailable(report, ("advice", "advis"), "advice"))
    else:
        ip = adv.interview_prep
        if ip.likely_questions:
            out.append("<h3>Likely questions</h3>" + "".join(
                f'<div class="item"><p>{pill("tag", q.type)} <strong>{e(q.question)}</strong></p>'
                f'<p class="muted">Why likely: {e(q.why_likely)}</p><p>Strategy: {e(q.answer_strategy)}</p></div>'
                for q in ip.likely_questions))
        if ip.brush_up:
            out.append("<h3>Brush up</h3>" + table(["Skill", "Why", "Quick prep"],
                       [[e(b.skill), e(b.why), e(b.quick_prep)] for b in ip.brush_up]))
        if ip.company_research_todo:
            out.append("<h3>Company research</h3><ul class=\"todo\">" + "".join(
                f"<li>&#9744; {e(t)}</li>" for t in ip.company_research_todo) + "</ul>")
        if ip.talking_points:
            out.append("<h3>Talking points</h3>" + table(["Their need", "Your experience"],
                       [[e(t.their_need), e(t.your_experience)] for t in ip.talking_points]))
    out.append("</section>")
    return "".join(out)


def footer(report):
    models = ", ".join(f"{k}: {v}" for k, v in report.models.items()) or "none"
    warn = "<h3>Warnings</h3>" + ul(e(w) for w in report.warnings) if report.warnings else ""
    return (f"<footer><p>Generated {e(report.generated_at.strftime('%Y-%m-%d %H:%M'))} &middot; "
            f"models: {e(models)} &middot; run cost ${report.cost_usd:.4f}</p>{warn}</footer>")


def render(report):
    title = f"{report.posting.posting.title} - application report"
    body = "".join([banner(report), header(report), legitimacy(report), fit_section(report), resume_section(report),
                    cover_section(report), interview_section(report), footer(report)])
    return (f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)}</title>'
            f"<style>\n{CSS}\n</style></head>\n<body><main>{body}</main></body></html>\n")


def mock_report():
    """A report with enough varied content to check the layout by eye."""
    S = schemas
    sig = lambda t, sev, cat, f, ev, src, url=None: S.LegitimacySignal(
        type=t, severity=sev, category=cat, finding=f, evidence=ev, source=src, source_url=url)
    assessment = mock.fake_instance(S.LegitimacyAssessment, {
        "verdict": "red", "confidence": "high",
        "summary": "The posting asks for a SIN before any interview and uses a free email address.",
        "recommendation": "Do not apply through this posting. Look for the role on the company's own careers page.",
        "signals": [
            sig("red", "critical", "pii_request", "Asks for a SIN with the application.", "Please send your SIN and a void cheque.", "posting_text"),
            sig("red", "major", "email_domain", "Recruiter writes from a free mail provider.", "hr.acme.jobs@gmail.com", "posting_text"),
            sig("green", "minor", "web_presence", "The company has a real website.", "acme.com, careers page", "web_search", "https://example.com/careers"),
        ],
        "checks_not_completed": ["Careers page search found nothing"],
        "safe_next_steps": ["Search for the role on the company's own website.", "Call the company's main number."]})
    legit = mock.fake_instance(S.LegitimacyResult, {
        "assessment": assessment, "final_verdict": "red",
        "rule_escalations": ["A request for a SIN is a critical signal, so the verdict is red."],
        "prechecks": ["Posting text contains 1 sensitive-information request."],
        "domains": [S.DomainCandidate(domain="gmail.com", label="free_mail", seen_in="application_instructions")],
        "salary_check": "Listed pay is 40% above the market median for similar co-op roles.",
        "tool_calls": [S.ToolCallRecord(name="web_search", arguments={"query": "\"Acme\" careers", "site": None}, summary="5 results")]})
    req = lambda i, kind, text, w: S.Requirement(id=i, kind=kind, text=text, weight=w)
    row = lambda r, st, ev, earned, poss: S.ScoredRequirement(
        requirement=r, status=st, resume_evidence=ev, note=f"Resume {st} this requirement.", earned=earned, possible=poss)
    rows = [row(req("r1", "required_skill", "Python", 1.0), "met", "Skills section, Chat app project", 1.0, 1.0),
            row(req("r2", "required_skill", "SQL", 1.0), "partial", "One course project", 0.5, 1.0),
            row(req("r3", "experience", "1+ year of experience", 2.0), "missing", None, 0.0, 2.0),
            row(req("r4", "preferred_skill", "Docker", 0.5), "met", "Lab 6", 0.5, 0.5)]
    fit = mock.fake_instance(S.FitAssessment, {
        "score": 47, "band": "stretch", "band_message": config.FIT_BANDS[2][2], "rows": rows,
        "breakdown": {"required_skill": {"met": 1, "partial": 1, "missing": 0, "earned": 1.5, "possible": 2.0},
                      "experience": {"met": 0, "partial": 0, "missing": 1, "earned": 0.0, "possible": 2.0}},
        "transferable_strengths": ["Team project leadership"], "summary": "Solid skills, thin work history."})
    posting = mock.fake_instance(S.JobRecord)
    report = mock.fake_instance(S.ApplicationReport, {
        "posting": posting, "legitimacy": legit, "fit": fit,
        "warnings": ["Company research was skipped."], "cost_usd": 0.0123,
        "models": {"agent": config.AGENT_MODEL, "synth": config.SYNTH_MODEL}})
    return report


def main(argv):
    mock_run = "--mock" in argv
    args = [a for a in argv if a != "--mock"]
    if mock_run:
        report = mock_report()
    elif args:
        report = schemas.ApplicationReport.model_validate_json(Path(args[0]).read_text(encoding="utf-8"))
    else:
        sys.exit("usage: python src/report_html.py <run.json> [out.html]  |  --mock")
    out = Path(args[1]) if len(args) > 1 else config.output_paths(mock=True).report_html
    runtime.write_text(out, render(report))
    print(out)


if __name__ == "__main__":
    main(sys.argv[1:])
