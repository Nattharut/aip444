"""Market statistics and report text, all computed in code. The LLM only writes the insights."""
import hashlib
from statistics import median

import schemas
from extract import current_age
from skills import normalize_skill, skill_key

# Full-time hours per year, the usual basis for converting salary periods.
HOURS_PER_YEAR = 2080


def _counts(values):
    out = {}
    for value in values:
        out[value] = out.get(value, 0) + 1
    return out


def _skill_stats(per_posting, n):
    """per_posting: list of (required names, preferred names), one entry per posting."""
    names, required, preferred, mentioned = {}, {}, {}, {}
    for req, pref in per_posting:
        # A posting counts once per skill per list, even if it repeats the skill.
        req_keys = {skill_key(s) for s in req}
        pref_keys = {skill_key(s) for s in pref}
        for name in [*req, *pref]:
            names.setdefault(skill_key(name), normalize_skill(name))
        for key in req_keys:
            required[key] = required.get(key, 0) + 1
        for key in pref_keys:
            preferred[key] = preferred.get(key, 0) + 1
        for key in req_keys | pref_keys:
            mentioned[key] = mentioned.get(key, 0) + 1
    stats = [
        schemas.SkillStat(skill=names[key], required_count=required.get(key, 0),
                          preferred_count=preferred.get(key, 0), postings_pct=round(100 * mentioned[key] / n, 1))
        for key in names if key
    ]
    stats.sort(key=lambda s: (-(s.required_count + s.preferred_count), -s.required_count, s.skill))
    return stats


def _spread(values, key_min="min", key_max="max"):
    if not values:
        return {key_min: None, "median": None, key_max: None}
    return {key_min: min(values), "median": median(values), key_max: max(values)}


def _hourly(amount, period):
    if period == "hour":
        return amount
    if period == "year":
        return amount / HOURS_PER_YEAR
    if period == "month":
        return amount * 12 / HOURS_PER_YEAR
    return None


def _salary_stats(records):
    groups = {}
    estimates = not_listed = 0
    for rec in records:
        sal = rec.posting.salary
        if sal is None:
            not_listed += 1
            continue
        if sal.source != "employer":
            estimates += 1
            continue
        amounts = [a for a in (sal.min_amount, sal.max_amount) if a is not None]
        if not amounts:
            not_listed += 1
            continue
        low, high = _hourly(min(amounts), sal.period), _hourly(max(amounts), sal.period)
        if low is None:
            # Period unknown, so the amounts cannot be compared with anything else.
            continue
        groups.setdefault(sal.currency or "unknown", []).append((rec.slug, sal, low, high))

    out = {}
    for currency, rows in groups.items():
        lows, highs = [r[2] for r in rows], [r[3] for r in rows]
        mids = [(lo + hi) / 2 for lo, hi in zip(lows, highs)]
        out[currency] = {
            "count": len(rows),
            "hourly_min": round(min(lows), 2),
            "hourly_max": round(max(highs), 2),
            "hourly_median_midpoint": round(median(mids), 2),
            "annual_min": round(min(lows) * HOURS_PER_YEAR, 2),
            "annual_max": round(max(highs) * HOURS_PER_YEAR, 2),
            "postings": [{"slug": slug, "raw_text": sal.raw_text, "period": sal.period} for slug, sal, _, _ in rows],
        }
    # MarketStats types salary_by_currency as dict[str, dict], so the counts are wrapped.
    out["_excluded_estimates"] = {"count": estimates}
    out["_not_listed"] = {"count": not_listed}
    return out


def compute_stats(records, today):
    n = len(records)
    postings = [r.posting for r in records]

    education = []
    for p in postings:
        if p.education:
            text = p.education + (" (equivalent experience accepted)" if p.equivalent_experience_accepted else "")
            if text not in education:
                education.append(text)

    years = [p.experience_years_min for p in postings if p.experience_years_min is not None]
    exp = _spread(years)
    exp["postings_stating"] = len(years)

    ages = [a for a in (current_age(r, today) for r in records) if a is not None]
    age = _spread(ages)
    age["postings_with_date"] = len(ages)

    return schemas.MarketStats(
        posting_count=n,
        skills=_skill_stats([(p.required_skills, p.preferred_skills) for p in postings], n),
        soft_skills=_skill_stats([(p.soft_skills, []) for p in postings], n),
        seniority_counts=_counts(p.seniority for p in postings),
        remote_counts=_counts(p.remote_status for p in postings),
        employment_type_counts=_counts(p.employment_type for p in postings),
        experience_years=exp,
        education=education,
        salary_by_currency=_salary_stats(records),
        age_days=age,
        companies=sorted({p.company for p in postings if p.company}),
    )


def fingerprint(records):
    """Changes only when a posting or its research changes, so an unchanged market skips the LLM call."""
    lines = sorted(f"{r.slug}|{r.source.sha256}|{r.research.status}" for r in records)
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def _research_line(research):
    if research.status != "ok" or research.result is None:
        if research.status == "failed":
            return f"research failed: {research.error}"
        return f"research {research.status}"
    res = research.result
    parts = [res.industry or "industry unknown", res.size or "size unknown"]
    parts += [n.headline for n in res.recent_news[:2]]
    parts += [c.signal for c in res.culture_signals[:2]]
    if res.concerns:
        parts.append("concerns: " + ", ".join(res.concerns))
    return "; ".join(parts)


def compact_summaries(records, today):
    blocks = []
    for rec in records:
        p = rec.posting
        age = current_age(rec, today)
        head = f"[{rec.slug}] {p.title} @ {p.company or 'unknown company'} | {p.location or 'location not listed'} ({p.remote_status})"
        head += f" | {p.term or 'term not listed'} | {p.seniority}"
        head += f" | posted {age} days ago" if age is not None else " | posting date unknown"

        sal = p.salary
        if sal is None or not sal.raw_text:
            pay = "not listed"
        else:
            pay = sal.raw_text + (" [job board estimate]" if sal.source == "job_board_estimate" else "")

        lines = [
            head,
            f"Required: {', '.join(p.required_skills) or 'none'} | Preferred: {', '.join(p.preferred_skills) or 'none'}"
            f" | Soft: {', '.join(p.soft_skills) or 'none'}",
            f"Experience: {p.experience_text or 'not listed'} | Education: {p.education or 'not listed'} | Salary: {pay}",
            f"Responsibilities: {'; '.join(p.responsibilities[:6]) or 'none'}",
            f"Company research ({rec.research.status}): {_research_line(rec.research)}",
        ]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def _point(item):
    slugs = ", ".join(item.evidence_slugs)
    return f"- {item.point} (postings: {slugs})" if slugs else f"- {item.point}"


def _bullets(items):
    return [f"- {text}" for text in items] or ["_None found._"]


def _cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def _money(value):
    return f"{value:,.2f}"


def render_market_md(analysis, records):
    stats, insights = analysis.stats, analysis.insights
    by_slug = {r.slug: r for r in records}
    models = ", ".join(f"{role}: {name}" for role, name in analysis.models.items()) or "none"
    lines = [
        f"# Job Market Analysis: {stats.posting_count} co-op / intern postings",
        "",
        f"Generated {analysis.generated_at:%Y-%m-%d}. Models: {models}. Cost: ${analysis.cost_usd:.4f}.",
        "",
        "## Executive summary",
        "",
    ]
    lines.append(insights.executive_summary if insights else f"_Insights unavailable: {analysis.insights_error}_")

    lines += ["", "## Postings analyzed", "", "| Posting | Company | Location | Posted (days ago) | Pay | Research |", "|---|---|---|---|---|---|"]
    for ref in analysis.postings:
        rec = by_slug.get(ref.slug)
        if rec is None:
            lines.append(f"| {_cell(ref.title)} `{ref.slug}` | {_cell(ref.company or '-')} | - | - | - | - |")
            continue
        p = rec.posting
        age = current_age(rec, analysis.generated_at.date())
        sal = p.salary
        pay = "not listed" if sal is None or not sal.raw_text else sal.raw_text + (" (estimate)" if sal.source == "job_board_estimate" else "")
        lines.append(f"| {_cell(p.title)} `{rec.slug}` | {_cell(p.company or '-')} | {_cell(p.location or '-')} | "
                     f"{age if age is not None else '-'} | {_cell(pay)} | {rec.research.status} |")

    lines += ["", "## Most requested skills", "", "| Skill | Required in | Preferred in | % of postings |", "|---|---|---|---|"]
    for s in stats.skills[:25]:
        lines.append(f"| {_cell(s.skill)} | {s.required_count} | {s.preferred_count} | {s.postings_pct} |")
    if insights:
        lines += ["", *[_point(c) for c in insights.skill_clusters]]

    lines += ["", "## Soft skills", ""]
    lines.append(", ".join(f"{s.skill} ({s.required_count})" for s in stats.soft_skills) or "_None listed._")

    exp = stats.experience_years
    lines += ["", "## Experience and education", ""]
    if exp["postings_stating"]:
        lines.append(f"{exp['postings_stating']:g} of {stats.posting_count} postings state minimum years of experience: "
                     f"min {exp['min']:g}, median {exp['median']:g}, max {exp['max']:g}.")
    else:
        lines.append("No posting states a minimum number of years of experience.")
    if insights:
        lines += ["", insights.experience_education_patterns]
    lines += ["", "Education asked for:", "", *_bullets(stats.education)]

    sal = stats.salary_by_currency
    lines += ["", "## Pay", ""]
    currencies = {k: v for k, v in sal.items() if not k.startswith("_")}
    if currencies:
        lines += ["| Currency | Postings | Hourly range | Median hourly midpoint | Annual range (2,080 h) |", "|---|---|---|---|---|"]
        for cur, d in currencies.items():
            lines.append(f"| {cur} | {d['count']} | {_money(d['hourly_min'])} to {_money(d['hourly_max'])} | "
                         f"{_money(d['hourly_median_midpoint'])} | {_money(d['annual_min'])} to {_money(d['annual_max'])} |")
    else:
        lines.append("No posting lists employer-stated pay.")
    lines += ["", f"Job board estimates excluded: {sal['_excluded_estimates']['count']}. Postings with no salary: {sal['_not_listed']['count']}."]
    if insights:
        lines += ["", insights.salary_observations]

    if insights:
        lines += ["", "## Role patterns and responsibilities", "", *[_point(r) for r in insights.role_patterns], "",
                  "Recurring duties:", "", *_bullets(insights.responsibility_themes)]
        lines += ["", "## Trends", "", *([_point(t) for t in insights.trends] or ["_None found._"])]
        lines += ["", "## Companies and culture", "", insights.company_landscape, "",
                  *([_point(c) for c in insights.culture_expectations] or ["_None found._"])]
        lines += ["", "## Advice for applicants", "", *_bullets(insights.advice_for_applicants)]
    return "\n".join(lines) + "\n"
