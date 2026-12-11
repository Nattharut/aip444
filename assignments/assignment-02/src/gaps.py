"""Phase 2 gap analysis: resume vs market, triaged by a tool-using agent, rendered to Markdown."""
import json
import re

import config
from llm import load_prompt, run_agent
from schemas import GapAnalysis, MatchRow
from skills import skill_key

LEVEL_ORDER = {"quick_win": 0, "short_term": 1, "medium_term": 2, "long_term": 3}
LEVEL_TITLE = {"quick_win": "Quick wins (resume wording, today)", "short_term": "Short-term (days to weeks)",
               "medium_term": "Medium-term (weeks to months)", "long_term": "Long-term (significant time)"}
DEMAND_ORDER = {"high": 0, "medium": 1, "low": 2}
# Skills asked for by at least this many postings go in the match table; with
# fewer than 8 postings, a skill seen once is noise rather than a market signal.
MIN_MENTIONS = 2
MAX_MATCH_ROWS = 30

FINAL_INSTRUCTION = (
    "The research is over. Write the GapAnalysis JSON. Use only URLs that appear in the search results above; "
    "every gap needs at least one specific action, and every quick_win must quote resume evidence in current_state."
)


def match_table(resume, stats):
    """Which in-demand skills the resume lists, only shows in passing, or lacks. Deterministic, so it can be checked."""
    listed = {skill_key(s.name) for s in resume.hard_skills if s.listed_in_skills_section}
    mentioned = {skill_key(s.name) for s in resume.hard_skills}
    for item in [*resume.experience, *resume.projects]:
        mentioned.update(skill_key(t) for t in item.technologies)
    text = " ".join(json.dumps(item.model_dump()) for item in [*resume.experience, *resume.projects]).lower()

    rows = []
    for stat in stats.skills:
        if stat.required_count + stat.preferred_count < MIN_MENTIONS and len(rows) >= 10:
            continue
        key = skill_key(stat.skill)
        if key in listed:
            status = "listed"
        elif key in mentioned or re.search(r"(?<![\w.])" + re.escape(stat.skill.lower()) + r"(?![\w])", text):
            status = "evidenced_not_listed"
        else:
            status = "absent"
        rows.append(MatchRow(skill=stat.skill, postings_pct=stat.postings_pct, status=status))
        if len(rows) == MAX_MATCH_ROWS:
            break
    return rows


def validate_gaps(analysis, seen_urls, log):
    """Drop URLs no search returned, and order gaps by level, then demand."""
    seen = {u.rstrip("/") for u in seen_urls}
    dropped = 0
    for gap in analysis.gaps:
        for action in gap.actions:
            if action.url and action.url.rstrip("/") not in seen:
                action.url = None
                dropped += 1
        if not gap.actions:
            log.warn(f"Gap {gap.gap!r} has no action")
    if dropped:
        log.log("gaps", f"Dropped {dropped} action URL(s) not returned by any search")
    analysis.gaps.sort(key=lambda g: (LEVEL_ORDER[g.level], DEMAND_ORDER[g.demand]))
    counts = {level: sum(g.level == level for g in analysis.gaps) for level in LEVEL_ORDER}
    log.log("gaps", "Gap triage: " + ", ".join(f"{level} {n}" for level, n in counts.items()))


def run_gap_agent(ctx, resume, market_md, rows, posting_count):
    system = load_prompt("gap_analysis", TODAY=ctx.today.isoformat(), N=posting_count)
    table = "\n".join(f"- {r.skill}: {r.postings_pct:g}% of postings, {r.status}" for r in rows)
    user = (f"<market_analysis>\n{market_md}\n</market_analysis>\n\n<match_table>\n{table}\n</match_table>\n\n"
            f"<resume>\n{resume.model_dump_json(indent=1)}\n</resume>")
    return run_agent(ctx, "gaps", config.AGENT_MODEL, system, user, tools=["web_search"], schema=GapAnalysis,
                     max_rounds=config.GAP_MAX_ROUNDS, max_tool_calls=config.GAP_MAX_TOOL_CALLS,
                     final_instruction=FINAL_INSTRUCTION, temperature=0.3, final_model=config.SYNTH_MODEL)


def _link(action):
    resource = action.resource or ""
    if action.url:
        resource = f"[{resource or action.url}]({action.url})"
    return resource


def render_gap_md(record):
    """Markdown rendered from the JSON in code, so the two outputs can never disagree."""
    a = record.analysis
    lines = [
        "# Resume Gap Analysis",
        "",
        f"Generated {record.generated_at:%Y-%m-%d}. Model: {record.model}. Cost: ${record.cost_usd:.4f}. "
        f"Web searches: {len(record.queries)}.",
        "",
        "## Summary",
        "",
        a.summary,
        "",
        "## How the resume matches the market",
        "",
        "| Skill | % of postings | On the resume |",
        "|---|---|---|",
    ]
    label = {"listed": "Listed", "evidenced_not_listed": "Used, not listed in skills", "absent": "Missing"}
    lines += [f"| {r.skill} | {r.postings_pct:g}% | {label[r.status]} |" for r in record.match_table]
    lines += ["", "## Strengths", ""]
    for s in a.strengths:
        lines.append(f"- **{s.item}** ({s.market_frequency}). Evidence: {s.resume_evidence}. {s.how_to_leverage}")
    lines += ["", "## Gaps, triaged", ""]
    for level in LEVEL_ORDER:
        gaps = [g for g in a.gaps if g.level == level]
        if not gaps:
            continue
        lines += [f"### {LEVEL_TITLE[level]}", ""]
        for g in gaps:
            lines.append(f"**{g.gap}** ({g.category.replace('_', ' ')}, {g.demand} demand: {g.market_frequency})")
            lines.append("")
            lines.append(f"- Now: {g.current_state}")
            lines.append(f"- Why this level: {g.why_this_level}")
            for act in g.actions:
                extras = "; ".join(x for x in [_link(act), act.estimated_time, act.cost] if x)
                lines.append(f"- Action: {act.step}" + (f" ({extras})" if extras else ""))
            lines.append("")
    lines += ["## Unique value", ""]
    for u in a.unique_value:
        lines.append(f"- **{u.asset}**: {u.why_it_differentiates} How to present it: {u.how_to_present}")
    lines += ["", "## Priority plan (next three months)", ""]
    lines += [f"{i}. {step}" for i, step in enumerate(a.priority_plan, 1)]
    if record.queries:
        lines += ["", "## Searches run", ""] + [f"- {q}" for q in record.queries]
    return "\n".join(lines) + "\n"
