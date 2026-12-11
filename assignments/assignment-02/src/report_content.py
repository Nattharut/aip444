"""Phase 3 report content: resume edits, cover-letter guidance and interview prep for one posting."""
import json
import re

import config
from llm import load_prompt, structured_call
from schemas import ApplicationAdvice

# The spec: never tell a candidate with a reasonable match not to apply.
DISCOURAGING = re.compile(r"\b(?:don'?t|do not|should not|shouldn'?t|not worth) (?:bother )?apply(?:ing)?\b"
                          r"|\bnot qualified\b|\bunqualified\b", re.IGNORECASE)


def _excerpt(text, limit):
    return text if len(text) <= limit else text[:limit] + "\n[...truncated]"


def generate_advice(ctx, record, resume, legitimacy, fit, market_md, gap_md):
    research = record.research.result
    legit = ("unavailable" if legitimacy is None else
             f"verdict: {legitimacy.final_verdict}\n"
             + (f"recommendation: {legitimacy.assessment.recommendation}" if legitimacy.assessment else ""))
    fit_text = "unavailable" if fit is None else json.dumps({
        "score": fit.score, "band": fit.band, "band_message": fit.band_message, "summary": fit.summary,
        "transferable_strengths": fit.transferable_strengths,
        "requirements": [{"id": r.requirement.id, "text": r.requirement.text, "status": r.status,
                          "resume_evidence": r.resume_evidence, "note": r.note} for r in fit.rows],
    }, indent=1)
    user = "\n\n".join([
        f"<posting>\n{record.posting.model_dump_json(indent=1)}\n</posting>",
        f"<company_research>\n{research.model_dump_json(indent=1) if research else 'unavailable'}\n</company_research>",
        f"<legitimacy>\n{legit}\n</legitimacy>",
        f"<fit>\n{fit_text}\n</fit>",
        f"<resume>\n{resume.model_dump_json(indent=1)}\n</resume>",
        f"<market_summary>\n{_excerpt(market_md, 6000) if market_md else 'unavailable'}\n</market_summary>",
        f"<gap_analysis>\n{_excerpt(gap_md, 6000) if gap_md else 'unavailable'}\n</gap_analysis>",
    ])
    band_message = fit.band_message if fit else "Encourage applying if the role is a reasonable match."
    messages = [{"role": "system", "content": load_prompt("advice", TODAY=ctx.today.isoformat(), BAND_MESSAGE=band_message)},
                {"role": "user", "content": user}]
    ctx.log.status(f"Writing resume, cover letter and interview advice ({config.SYNTH_MODEL})...")
    advice = structured_call(ctx, "advice", config.SYNTH_MODEL, messages, ApplicationAdvice, temperature=0.4,
                             max_tokens=config.SYNTH_MAX_TOKENS)
    hit = DISCOURAGING.search(advice.model_dump_json())
    # For a posting that looks fraudulent, "do not apply" is the right advice.
    fraud = legitimacy is not None and legitimacy.final_verdict == "red"
    if hit and not ctx.mock and not fraud:
        ctx.log.log("advice", f"Advice discourages applying ({hit.group(0)!r}); asking for a rewrite")
        messages += [{"role": "assistant", "content": advice.model_dump_json()},
                     {"role": "user", "content": f"Your advice says {hit.group(0)!r}. The rules forbid telling the "
                                                 "candidate not to apply. Rewrite it as stretch or growth-target "
                                                 "advice and return the full JSON."}]
        advice = structured_call(ctx, "advice", config.SYNTH_MODEL, messages, ApplicationAdvice, temperature=0.4,
                                 max_tokens=config.SYNTH_MAX_TOKENS)
        if DISCOURAGING.search(advice.model_dump_json()):
            ctx.log.warn("The advice still contains discouraging wording after a rewrite")
    ctx.log.log("advice", f"Advice: {len(advice.resume_adaptation)} resume edits, "
                          f"{len(advice.interview_prep.likely_questions)} interview questions")
    return advice
