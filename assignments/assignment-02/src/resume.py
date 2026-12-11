"""Phase 2 resume parsing: PDF or DOCX -> ResumeRecord with contact details scrubbed."""
import re
from datetime import datetime
from pathlib import Path

import config
from documents import EMAIL_RE, URL_RE, read_document, sha256_file
from llm import load_prompt, structured_call
from schemas import ResumeData, ResumeExtraction, ResumeRecord, ResumeSource

PHONE_RE = re.compile(r"(?:\+?1[\s.-]?)?\(?\b\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}\b")
# Profile links without a scheme, e.g. "linkedin.com/in/someone" or "github.com/someone".
PROFILE_RE = re.compile(r"\b(?:linkedin\.com|github\.com|gitlab\.com)/[^\s,;)]+", re.IGNORECASE)
REMOVED = "[removed]"


def scrub_pii(extraction):
    """Remove the name and contact details from every string field.

    resume.json is committed to a public repository, so this is done in code
    rather than trusted to the prompt alone.
    """
    patterns = [EMAIL_RE, URL_RE, PROFILE_RE, PHONE_RE]
    name = (extraction.candidate_name or "").strip()
    if name:
        parts = [name] + [p for p in name.split() if len(p) >= 3]
        patterns.append(re.compile(r"\b(?:" + "|".join(re.escape(p) for p in sorted(parts, key=len, reverse=True)) + r")\b"))
    count = 0

    def clean(value):
        nonlocal count
        if isinstance(value, str):
            for pattern in patterns:
                value, n = pattern.subn(REMOVED, value)
                count += n
            return value
        if isinstance(value, list):
            return [clean(v) for v in value]
        if isinstance(value, dict):
            return {k: clean(v) for k, v in value.items()}
        return value

    data = clean(extraction.model_dump(exclude={"candidate_name"}))
    return ResumeData.model_validate(data), count


def extract_resume(ctx, path):
    path = Path(path)
    tag = "resume"
    doc = read_document(path)
    ctx.log.log(tag, f"Read {path.name}: {doc['type']}, {doc['char_count']:,} chars")
    messages = [{"role": "system", "content": load_prompt("extract_resume", TODAY=ctx.today.isoformat())},
                {"role": "user", "content": f"<resume>\n{doc['text']}\n</resume>"}]
    ctx.log.status(f"Parsing {path.name} ({config.EXTRACT_MODEL})...")
    extraction = structured_call(ctx, tag, config.EXTRACT_MODEL, messages, ResumeExtraction, temperature=0,
                                 max_tokens=config.SYNTH_MAX_TOKENS, reasoning=config.EXTRACT_REASONING)
    resume, scrubbed = scrub_pii(extraction)
    ctx.log.log(tag, f"Scrubbed {scrubbed} name/contact detail occurrence(s) before saving")
    ctx.log.log(tag, f"Extracted {len(resume.hard_skills)} hard skills "
                     f"({sum(s.listed_in_skills_section for s in resume.hard_skills)} in the skills section), "
                     f"{len(resume.soft_skills)} soft skills, {len(resume.experience)} roles, "
                     f"{len(resume.projects)} projects, {len(resume.education)} education entries, "
                     f"{len(resume.certifications)} certifications; total tech experience "
                     f"{resume.total_experience_years} years")
    # Resume file names usually contain the person's name, so it is not stored.
    return ResumeRecord(source=ResumeSource(file_name=f"resume{path.suffix.lower()}", sha256=sha256_file(path),
                                            type=doc["type"]),
                        extracted_at=datetime.now(), model=config.EXTRACT_MODEL, resume=resume)
