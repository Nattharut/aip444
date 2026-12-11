"""Phase 3 fit score: the LLM classifies each requirement as met/partial/missing; code computes the score."""
import config
from llm import load_prompt, structured_call
from runtime import AppError
from schemas import FitAssessment, FitClassification, Requirement, ScoredRequirement


def build_requirements(posting):
    """Numbered requirements, so the model's answer can be checked for completeness id by id."""
    reqs = [Requirement(id=f"R{i}", kind="required_skill", text=s, weight=config.FIT_WEIGHTS["required_skill"])
            for i, s in enumerate(posting.required_skills, 1)]
    reqs += [Requirement(id=f"P{i}", kind="preferred_skill", text=s, weight=config.FIT_WEIGHTS["preferred_skill"])
             for i, s in enumerate(posting.preferred_skills, 1)]
    if posting.experience_years_min is not None or posting.experience_text:
        text = posting.experience_text or f"{posting.experience_years_min:g}+ years of experience"
        reqs.append(Requirement(id="E1", kind="experience", text=text, weight=config.FIT_WEIGHTS["experience"]))
    if posting.education:
        text = posting.education + (" (or equivalent experience)" if posting.equivalent_experience_accepted else "")
        reqs.append(Requirement(id="D1", kind="education", text=text, weight=config.FIT_WEIGHTS["education"]))
    return reqs


def classify(ctx, reqs, posting, resume):
    """One structured call; a second one if any requirement id was left out."""
    system = load_prompt("fit", TODAY=ctx.today.isoformat())
    context = (f"Title: {posting.title}\nSeniority: {posting.seniority}\nTerm: {posting.term or 'not listed'}\n"
               f"Experience: {posting.experience_text or 'not listed'}\nEducation: {posting.education or 'not listed'}")
    user = ("<requirements>\n" + "\n".join(f"{r.id} ({r.kind}): {r.text}" for r in reqs) + "\n</requirements>\n\n"
            f"<posting_context>\n{context}\n</posting_context>\n\n<resume>\n{resume.model_dump_json(indent=1)}\n</resume>")
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    ids = {r.id for r in reqs}
    result = structured_call(ctx, "fit", config.SYNTH_MODEL, messages, FitClassification, temperature=0,
                             max_tokens=config.SYNTH_MAX_TOKENS)
    missing = sorted(ids - {a.requirement_id for a in result.assessments})
    if missing and not ctx.mock:
        ctx.log.log("fit", f"Classification left out {', '.join(missing)}; asking again")
        messages += [{"role": "assistant", "content": result.model_dump_json()},
                     {"role": "user", "content": f"You did not classify {', '.join(missing)}. Return the full JSON "
                                                 "again with every requirement id classified exactly once."}]
        result = structured_call(ctx, "fit", config.SYNTH_MODEL, messages, FitClassification, temperature=0,
                                 max_tokens=config.SYNTH_MAX_TOKENS)
    return result


def score(reqs, classification, log):
    """Weighted share of requirements met. Preferred skills are capped at FIT_PREFERRED_CAP of the total,
    so a long wish list can't sink a candidate who meets every hard requirement."""
    by_id = {a.requirement_id: a for a in classification.assessments}
    core = sum(r.weight for r in reqs if r.kind != "preferred_skill")
    preferred = sum(r.weight for r in reqs if r.kind == "preferred_skill")
    cap = core * config.FIT_PREFERRED_CAP / (1 - config.FIT_PREFERRED_CAP) if core else preferred
    scale = cap / preferred if preferred > cap else 1.0

    rows, breakdown = [], {}
    for r in reqs:
        a = by_id.get(r.id)
        status = a.status if a else "unassessed"
        possible = 0.0 if status == "unassessed" else r.weight * (scale if r.kind == "preferred_skill" else 1.0)
        earned = possible * config.FIT_CREDIT.get(status, 0.0)
        rows.append(ScoredRequirement(requirement=r, status=status, resume_evidence=a.resume_evidence if a else None,
                                      note=a.note if a else "not assessed by the model", earned=round(earned, 3),
                                      possible=round(possible, 3)))
        b = breakdown.setdefault(r.kind, {"met": 0, "partial": 0, "missing": 0, "unassessed": 0,
                                          "earned": 0.0, "possible": 0.0})
        b[status] += 1
        b["earned"] = round(b["earned"] + earned, 3)
        b["possible"] = round(b["possible"] + possible, 3)
        log.log("fit", f"Fit scoring: {r.id} {r.text} -> {status}"
                       + (f" ({a.resume_evidence})" if a and a.resume_evidence else "") + f" {earned:.2f}/{possible:.2f}")

    earned_total = sum(row.earned for row in rows)
    possible_total = sum(row.possible for row in rows)
    pct = round(100 * earned_total / possible_total) if possible_total else 0
    band, message = next((name, msg) for floor, name, msg in config.FIT_BANDS if pct >= floor)
    if not possible_total:
        message = "The posting lists no concrete requirements to score against; judge the fit from the description."
    for kind, b in breakdown.items():
        log.log("fit", f"Fit breakdown: {kind}: {b['met']} met, {b['partial']} partial, {b['missing']} missing, "
                       f"{b['earned']:.2f}/{b['possible']:.2f}")
    if scale < 1:
        log.log("fit", f"Preferred skills capped at {config.FIT_PREFERRED_CAP:.0%} of the total (scaled x{scale:.2f})")
    log.log("fit", f"Overall fit: {pct}% ({band}) = {earned_total:.2f} earned / {possible_total:.2f} possible")
    return FitAssessment(score=pct, band=band, band_message=message, rows=rows, breakdown=breakdown,
                         transferable_strengths=classification.transferable_strengths, summary=classification.summary)


def assess_fit(ctx, posting, resume):
    reqs = build_requirements(posting)
    ctx.log.status(f"Scoring fit against {len(reqs)} requirements ({config.SYNTH_MODEL})...")
    if not reqs:
        raise AppError("the posting has no requirements to score against")
    classification = classify(ctx, reqs, posting, resume)
    return score(reqs, classification, ctx.log)
