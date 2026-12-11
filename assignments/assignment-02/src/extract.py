"""Phase 1 extraction: one posting PDF -> a validated JobRecord (reused by Phase 3)."""
import re
from datetime import date, datetime, timedelta
from pathlib import Path

import config
from documents import capture_date, find_emails, find_urls, read_document, sha256_file
from llm import load_prompt, structured_call
from schemas import AgeInfo, JobPosting, JobRecord, ResearchRecord, SourceInfo
from skills import dedupe_skills, skill_key

CAPTURE_SOURCE_TEXT = {
    "pdf_metadata": "from the PDF's creation date, set when the page was saved",
    "file_mtime": "from the file's modification time, an approximation",
    "extraction_date": "unknown, so today's date is used as an approximation",
}


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60].rstrip("-") or "posting"


def _squash(text):
    return " ".join(text.lower().split())


def appears_in(snippet, haystack):
    """Whether a quoted snippet really is in the posting (ignoring case and whitespace)."""
    return bool(snippet) and _squash(snippet) in haystack


def verify_verbatim(posting, text, log, tag):
    """Null out "verbatim" fields that are not in the posting text, so a hallucinated date or salary can't survive."""
    haystack = _squash(text)
    notes = []
    if posting.posting_date_evidence and not appears_in(posting.posting_date_evidence, haystack):
        log.log(tag, f"Date evidence {posting.posting_date_evidence!r} is not in the posting text; discarded the date")
        notes.append(f"Discarded a posting date whose evidence was not in the text ({posting.posting_date_evidence!r}).")
        posting.posting_date_evidence, posting.posted_date, posting.posting_age_days = None, None, None
        posting.posting_date_kind = "not_listed"
    salary = posting.salary
    if salary and not appears_in(salary.raw_text or "", haystack):
        log.log(tag, f"Salary text {salary.raw_text!r} is not in the posting text; discarded the salary")
        notes.append("Discarded a salary that could not be matched to the posting text.")
        posting.salary = None
    elif salary and salary.min_amount is not None and salary.max_amount is not None and salary.min_amount > salary.max_amount:
        salary.min_amount, salary.max_amount = salary.max_amount, salary.min_amount
    kept = [item for item in posting.sensitive_info_requested if appears_in(item, haystack)]
    if len(kept) != len(posting.sensitive_info_requested):
        log.log(tag, f"Dropped {len(posting.sensitive_info_requested) - len(kept)} sensitive-info request(s) "
                     "not found verbatim in the text")
    posting.sensitive_info_requested = kept

    posting.required_skills = dedupe_skills(posting.required_skills)
    required_keys = {skill_key(s) for s in posting.required_skills}
    posting.preferred_skills = [s for s in dedupe_skills(posting.preferred_skills) if skill_key(s) not in required_keys]
    if notes:
        posting.extraction_notes = " ".join(filter(None, [posting.extraction_notes, *notes]))


def compute_age(posting, captured, capture_source, today):
    """Posting age in days as of today, computed in code rather than trusted to the model's arithmetic."""
    if posting.posting_date_kind == "absolute" and posting.posted_date:
        try:
            posted = date.fromisoformat(posting.posted_date)
        except ValueError:
            return AgeInfo(posting_age_days=None, basis="not_listed", posted_date=None, llm_value=None,
                           note=f"Unparseable posted_date {posting.posted_date!r}")
        if posted > today:
            return AgeInfo(posting_age_days=None, basis="not_listed", posted_date=None, llm_value=None,
                           note=f"posted_date {posted} is in the future")
        return AgeInfo(posting_age_days=(today - posted).days, basis="absolute", posted_date=posted,
                       llm_value=None, note=f"posted {posted}; today {today}")
    if posting.posting_date_kind == "relative" and posting.posting_age_days is not None:
        posted = captured - timedelta(days=posting.posting_age_days)
        basis = "relative_to_extraction_date_approx" if capture_source == "extraction_date" else "relative_to_capture"
        note = (f"{posting.posting_age_days} days before capture {captured} -> posted {posted}; today {today}")
        if capture_source != "pdf_metadata":
            note += f" (capture date {CAPTURE_SOURCE_TEXT[capture_source]})"
        return AgeInfo(posting_age_days=(today - posted).days, basis=basis, posted_date=posted,
                       llm_value=posting.posting_age_days, note=note)
    return AgeInfo(posting_age_days=None, basis="not_listed", posted_date=None, llm_value=None,
                   note="the posting has no date")


def current_age(record, today):
    """Age as of today: stored ages go stale, so later phases recompute from posted_date."""
    if record.age.posted_date:
        return (today - record.age.posted_date).days
    return record.age.posting_age_days


def extract_posting(ctx, path, model=None):
    """Read and extract one posting. Raises AppError for unreadable files and invalid model output."""
    path = Path(path)
    model = model or config.EXTRACT_MODEL
    tag = f"extract:{path.stem[:24]}"
    doc = read_document(path)
    captured, capture_source = capture_date(path, doc["pdf_created"], ctx.today)
    ctx.log.log(tag, f"Read {path.name}: {doc['pages']} page(s), {doc['char_count']:,} chars"
                     f"{' (truncated)' if doc['truncated'] else ''}; captured {captured} ({capture_source})")
    if capture_source == "extraction_date":
        ctx.log.warn(f"{path.name}: capture date unknown, using today's date as an approximation for relative dates")

    system = load_prompt("extract_posting", TODAY=ctx.today.isoformat(), CAPTURE_DATE=captured.isoformat(),
                         CAPTURE_SOURCE=CAPTURE_SOURCE_TEXT[capture_source])
    user = f"File: {path.name}\n\n<posting>\n{doc['text']}\n</posting>"
    posting = structured_call(ctx, tag, model, [{"role": "system", "content": system}, {"role": "user", "content": user}],
                              JobPosting, temperature=0, max_tokens=config.EXTRACT_MAX_TOKENS,
                              reasoning=config.EXTRACT_REASONING)
    if not ctx.mock:
        verify_verbatim(posting, doc["text"], ctx.log, tag)

    age = compute_age(posting, captured, capture_source, ctx.today)
    salary = posting.salary
    ctx.log.log(tag, f"Extracted: {posting.title!r} at {posting.company!r}; {len(posting.required_skills)} required "
                     f"skills, {len(posting.preferred_skills)} preferred; seniority {posting.seniority}; "
                     f"remote {posting.remote_status}")
    ctx.log.log(tag, "Salary field: " + (f"{salary.min_amount}-{salary.max_amount} {salary.currency}/{salary.period} "
                                         f"({salary.source})" if salary else "not listed"))
    ctx.log.log(tag, f"posting_age_days: {age.posting_age_days} ({age.basis}: {age.note})")
    if posting.extraction_notes:
        ctx.log.log(tag, f"Extraction notes: {posting.extraction_notes}")

    now = datetime.now()
    source = SourceInfo(file_name=path.name, sha256=sha256_file(path), pages=doc["pages"], char_count=doc["char_count"],
                        truncated=doc["truncated"], capture_date=captured, capture_date_source=capture_source,
                        emails=find_emails(doc["text"]), urls=find_urls(doc["text"]))
    return JobRecord(slug=slugify(f"{posting.title}-{posting.company or 'unknown'}"), extracted_at=now,
                     today_used=ctx.today, model=model, posting=posting, age=age, source=source,
                     research=ResearchRecord(status="skipped", researched_at=now))


if __name__ == "__main__":
    # python src/extract.py <posting.pdf> [--model=ID] [--debug] [--mock]: one extraction, printed (model bake-off).
    import argparse

    import llm
    import runtime

    parser = argparse.ArgumentParser(description="Extract one posting and print the JSON (no research, nothing saved).")
    parser.add_argument("pdf")
    parser.add_argument("--model", default=config.EXTRACT_MODEL)
    runtime.add_common_args(parser, "market")
    args = parser.parse_args()
    ctx = llm.make_ctx(args)
    try:
        record = extract_posting(ctx, args.pdf, model=args.model)
    except runtime.AppError as err:
        runtime.fail(str(err))
    print(record.model_dump_json(indent=2, exclude={"research"}))
    print(f"cost ${ctx.budget.cost:.5f}", file=__import__("sys").stderr)
