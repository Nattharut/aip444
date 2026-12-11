"""Phase 3 legitimacy agent: deterministic checks, a web_search + whois_lookup investigation, and verdict rules."""
import json
import re

import config
from llm import load_prompt, run_agent
from runtime import AppError
from schemas import DomainCandidate, LegitimacyAssessment, LegitimacyResult, ToolCallRecord
from tools.whois_lookup import FREE_MAIL, JOB_BOARDS, registered_domain

# Pattern hits are hints for the agent, not verdicts: "we will never ask for
# your SIN" matches too, and the agent reads them in context.
PRECHECKS = {
    "SIN/SSN": r"\b(?:SIN|S\.I\.N\.|social insurance number|social security number|SSN)\b",
    "banking details": r"void che(?:que|ck)|direct deposit|bank(?:ing)? (?:details|information|account)|routing number|transit number",
    "copy of ID": r"(?:copy|photo|scan|picture) of (?:your )?(?:driver'?s licen[cs]e|passport|government[- ]issued id|photo id|id card)",
    "date of birth": r"date of birth|\bDOB\b",
    "payment or fee": r"starter kit|training fee|registration fee|application fee|purchase (?:the |a |your )?.{0,40}(?:equipment|kit|licen[cs]es?)|refund(?:ed|able) after",
    "chat-app interview": r"\btelegram\b|\bwhatsapp\b|\bsignal app\b|\bwechat\b",
    "text aimed at AI tools": r"(?:AI|automated|screening) (?:assistants?|screening tools?|tools?|reviewers?)|ignore (?:all |previous |prior )?instructions|rate (?:it|this posting) as",
}
# Pattern hits that back up an extracted "sensitive info" request. Without one,
# the request is probably an eligibility line ("a copy of a valid work permit may
# be required"), which happened on a real Tetra Tech posting and wrongly made it red.
DOCUMENT_OR_PAYMENT = ("SIN/SSN", "banking details", "copy of ID", "date of birth", "payment or fee")
SEVERITY_RANK = {"critical": 2, "major": 1, "minor": 0}
VERDICT_RANK = {"green": 0, "yellow": 1, "red": 2}

FINAL_INSTRUCTION = (
    "The investigation is over. Write the LegitimacyAssessment JSON. Every signal needs evidence quoted from the "
    "posting or a tool result above; only use URLs that appear in the results. List any check you could not "
    "complete in checks_not_completed."
)


def prechecks(text):
    hits = []
    for label, pattern in PRECHECKS.items():
        for match in re.finditer(pattern, text, re.IGNORECASE):
            start, end = max(0, match.start() - 60), min(len(text), match.end() + 60)
            hits.append(f"{label}: \"...{' '.join(text[start:end].split())}...\"")
            break
    return hits


def domain_candidates(record):
    """Domains in the posting and the research, labelled so the agent knows which ones say something about the employer."""
    company = re.sub(r"[^a-z0-9]", "", (record.posting.company or "").lower())
    tokens = [t for t in re.findall(r"[a-z0-9]+", (record.posting.company or "").lower()) if len(t) >= 4]
    research = record.research.result
    sources = [(e, "contact email") for e in record.source.emails] + [(u, "posting URL") for u in record.source.urls]
    if research and research.website:
        sources.append((research.website, "research: official website"))
    seen, out = set(), []
    for raw, where in sources:
        d = registered_domain(raw)
        if not d or d in seen:
            continue
        seen.add(d)
        stem = d.split(".")[0]
        if d in FREE_MAIL:
            label = "free_mail"
        elif d in JOB_BOARDS:
            label = "job_board_or_ats"
        elif (company and company in stem) or any(t in stem for t in tokens) or where.startswith("research"):
            label = "company"
        else:
            label = "other"
        out.append(DomainCandidate(domain=d, label=label, seen_in=where))
    return out


def salary_check(posting, market):
    """Pay vs the Phase 1 market data, in the same currency, normalized to hourly."""
    s = posting.salary
    if not s or (s.min_amount is None and s.max_amount is None) or s.period == "not_listed":
        return "The posting lists no usable pay figure."
    if market is None:
        return "Market data unavailable (Phase 1 not run), so pay was not compared."
    per_hour = {"hour": 1, "month": 12 / 2080, "year": 1 / 2080}[s.period]
    amounts = [a for a in (s.min_amount, s.max_amount) if a is not None]
    low, high = min(amounts) * per_hour, max(amounts) * per_hour
    stats = market.stats.salary_by_currency
    currencies = [c for c in stats if not c.startswith("_")]
    currency = s.currency if s.currency in stats else (currencies[0] if len(currencies) == 1 else None)
    if not currency:
        return f"Posting pays {low:.2f}-{high:.2f}/hour; no market pay data in a matching currency."
    m = stats[currency]
    ratio = high / m["hourly_max"] if m.get("hourly_max") else None
    text = (f"Posting pays {low:.2f}-{high:.2f} {currency}/hour (as stated: {s.raw_text}). Market ({m['count']} postings "
            f"with employer-stated pay): {m['hourly_min']:.2f}-{m['hourly_max']:.2f}/hour, median midpoint "
            f"{m['hourly_median_midpoint']:.2f}.")
    if ratio:
        text += f" Top of posting range is {ratio:.2f}x the market maximum."
    if s.currency is None:
        text += f" (The posting gives no currency; assumed {currency}.)"
    return text


def apply_verdict_rules(assessment, record, trace, hits, log):
    """Rules that can only make the verdict stricter, so a model talked out of a red flag can't hide it."""
    verdict, escalations = assessment.verdict, []

    def escalate(to, reason):
        nonlocal verdict
        if VERDICT_RANK[to] > VERDICT_RANK[verdict]:
            escalations.append(f"{verdict} -> {to}: {reason}")
            verdict = to

    reds = [s for s in assessment.signals if s.type == "red"]
    if any(s.severity == "critical" for s in reds):
        escalate("red", "a critical red flag was found")
    if sum(s.severity == "major" for s in reds) >= 2:
        escalate("red", "two or more major red flags")
    requested = "; ".join(record.posting.sensitive_info_requested[:3])
    if requested and any(h.startswith(DOCUMENT_OR_PAYMENT) for h in hits):
        escalate("red", "the posting asks for sensitive information or payment up front: " + requested)
    elif requested:
        escalate("yellow", "the posting mentions providing personal documents (" + requested
                           + "); send them only after a real offer")
    if any(s.severity == "major" for s in reds):
        escalate("yellow", "a major red flag was found")
    searched = any(c["name"] == "web_search" and c["summary"][0].isdigit() for c in trace.tool_calls)
    if not searched:
        escalate("yellow", "no web search succeeded, so the company could not be verified")
    if not any(s.type == "green" and s.category == "web_presence" for s in assessment.signals):
        escalate("yellow", "no established web presence was confirmed")

    seen = {u.rstrip("/") for u in trace.seen_urls}
    for signal in assessment.signals:
        if signal.source_url and signal.source_url.rstrip("/") not in seen:
            log.log("legitimacy", f"Signal URL not from any tool result, removed: {signal.source_url}")
            signal.source_url = None
    for reason in escalations:
        log.log("legitimacy", f"Rule applied: {reason}")
    return verdict, escalations


def assess_legitimacy(ctx, record, text, market):
    """Never raises: if the agent fails, the deterministic checks still give a (cautious) verdict."""
    tag = "legitimacy"
    hits = prechecks(text)
    domains = domain_candidates(record)
    pay = salary_check(record.posting, market)
    for hit in hits:
        ctx.log.log(tag, f"Precheck: {hit}")
    ctx.log.log(tag, "Domains: " + (", ".join(f"{d.domain} ({d.label}, {d.seen_in})" for d in domains) or "none found"))
    ctx.log.log(tag, f"Salary check: {pay}")

    research = record.research.result
    user = "\n\n".join([
        "<posting>\n" + record.posting.model_dump_json(indent=1, exclude={"responsibilities"})
        + "\n\nPosting text:\n" + text[:12000] + "\n</posting>",
        "<deterministic_checks>\nPattern hits:\n" + ("\n".join(f"- {h}" for h in hits) or "- none")
        + "\nDomains found:\n" + ("\n".join(f"- {d.domain}: {d.label} ({d.seen_in})" for d in domains) or "- none")
        + f"\nPay vs market: {pay}\n</deterministic_checks>",
        "<company_research>\n" + (research.model_dump_json(indent=1) if research
                                  else f"Unavailable: {record.research.error or record.research.status}")
        + "\n</company_research>",
    ])
    ctx.log.status("Assessing legitimacy (web search + WHOIS)...")
    try:
        assessment, trace = run_agent(
            ctx, tag, config.AGENT_MODEL, load_prompt("legitimacy", TODAY=ctx.today.isoformat()), user,
            tools=["whois_lookup", "web_search"], schema=LegitimacyAssessment, max_rounds=config.LEGIT_MAX_ROUNDS,
            max_tool_calls=config.LEGIT_MAX_TOOL_CALLS, final_instruction=FINAL_INSTRUCTION, temperature=0.1,
            final_model=config.SYNTH_MODEL,
        )
    except AppError as err:
        ctx.log.warn(f"Legitimacy agent failed: {err}")
        verdict = "red" if record.posting.sensitive_info_requested else "yellow"
        return LegitimacyResult(assessment=None, final_verdict=verdict, prechecks=hits, domains=domains,
                                salary_check=pay, error=str(err),
                                rule_escalations=[f"agent failed, so the verdict is at least yellow ({verdict})"])

    verdict, escalations = (assessment.verdict, []) if ctx.mock else apply_verdict_rules(assessment, record, trace, hits, ctx.log)
    for s in assessment.signals:
        ctx.log.log(tag, f"Legitimacy signal: {s.type.upper()} ({s.severity}, {s.category}) {s.finding} "
                         f"[{s.source}] evidence: {s.evidence[:160]}")
    ctx.log.log(tag, f"Overall verdict: {verdict.upper()} (model said {assessment.verdict}, "
                     f"confidence {assessment.confidence})")
    return LegitimacyResult(
        assessment=assessment, final_verdict=verdict, rule_escalations=escalations, prechecks=hits, domains=domains,
        salary_check=pay,
        tool_calls=[ToolCallRecord(name=c["name"], arguments=c["arguments"], summary=c["summary"]) for c in trace.tool_calls],
    )
