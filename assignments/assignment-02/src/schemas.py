"""Pydantic models for every stage. LLM models double as strict json_schema response formats."""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# extra="forbid" emits additionalProperties: false. The LLM models (listed in
# LLM_MODELS) have no defaults and no dict/date fields because strict structured
# outputs reject them; the stored models are free to use all of that.
class Base(BaseModel):
    model_config = ConfigDict(extra="forbid")


RemoteStatus = Literal["onsite", "hybrid", "remote", "not_listed"]
Seniority = Literal["intern_coop", "junior", "intermediate", "senior", "not_listed"]
EmploymentType = Literal["full_time", "part_time", "contract", "internship_coop", "not_listed"]
Severity = Literal["critical", "major", "minor"]
GapLevel = Literal["quick_win", "short_term", "medium_term", "long_term"]
Verdict = Literal["green", "yellow", "red"]
Confidence = Literal["high", "medium", "low"]


# ---- Phase 1: posting extraction (LLM) ----

class Salary(Base):
    min_amount: float | None = Field(description="Lower bound as a number, null if the posting does not state it; never guess")
    max_amount: float | None = Field(description="Upper bound as a number, null if the posting does not state it; a single figure goes in both min and max")
    currency: str | None = Field(description="ISO code such as CAD or USD; null if the posting does not state it")
    period: Literal["year", "month", "hour", "not_listed"] = Field(description="Pay period of the amounts; not_listed if unclear")
    raw_text: str | None = Field(description="Verbatim salary text from the posting, null if none")
    source: Literal["employer", "job_board_estimate"] = Field(
        description="job_board_estimate for figures a job board adds itself (e.g. Indeed 'estimated'); employer if the posting's own text states it"
    )


class JobPosting(Base):
    title: str = Field(description="Job title exactly as written in the posting")
    company: str | None = Field(description="Hiring company name, null if the posting does not state it; never guess")
    location: str | None = Field(description="Verbatim location text, null if the posting does not state it")
    remote_status: RemoteStatus = Field(description="onsite, hybrid or remote only if the posting says so; otherwise not_listed")
    employment_type: EmploymentType = Field(description="Type of employment as stated; not_listed if unclear")
    term: str | None = Field(description="Co-op or internship term or duration, e.g. 'Summer 2027, 4 months'; null if not stated")
    posting_date_evidence: str | None = Field(description="Verbatim text showing when it was posted, e.g. 'Posted 3 days ago'; null if none")
    posting_date_kind: Literal["absolute", "relative", "not_listed"] = Field(
        description="absolute for a calendar date, relative for 'N days ago' style text, not_listed if the posting has no date"
    )
    posted_date: str | None = Field(description="YYYY-MM-DD, only when the posting gives an absolute date; null otherwise")
    posting_age_days: int | None = Field(description="Age in days only when the posting gives a relative age such as '3 days ago'; null otherwise")
    required_skills: list[str] = Field(description="Skills and technologies the posting requires, one short name each; [] if none")
    preferred_skills: list[str] = Field(description="Skills the posting marks as nice to have, preferred or an asset, one short name each; [] if none")
    soft_skills: list[str] = Field(description="Interpersonal skills the posting asks for, e.g. communication; [] if none")
    seniority: Seniority = Field(description="Level the posting targets; not_listed if unclear")
    experience_years_min: float | None = Field(description="Minimum years of experience the posting requires; null if it does not state a number")
    experience_text: str | None = Field(description="Verbatim experience requirement, null if none")
    education: str | None = Field(description="Education requirement as written, null if none")
    equivalent_experience_accepted: bool = Field(description="true only if the posting says equivalent experience can replace the education requirement")
    salary: Salary | None = Field(description="Pay details, null if the posting lists no salary")
    responsibilities: list[str] = Field(description="Main duties, one short phrase each; [] if none")
    application_instructions: str | None = Field(description="Verbatim text on how or where to apply, including contact emails; null if none")
    sensitive_info_requested: list[str] = Field(
        description="Verbatim requests for SIN/SSN, banking details, government ID, date of birth or payment; [] if none"
    )
    extraction_notes: str | None = Field(description="Ambiguities or conflicts worth flagging, null if none")


# ---- Phase 1: stored ----

class SourceInfo(Base):
    file_name: str
    sha256: str
    pages: int
    char_count: int
    truncated: bool
    capture_date: date
    capture_date_source: Literal["pdf_metadata", "file_mtime", "extraction_date"]
    emails: list[str]
    urls: list[str]


class AgeInfo(Base):
    posting_age_days: int | None
    basis: Literal["absolute", "relative_to_capture", "relative_to_extraction_date_approx", "not_listed"]
    posted_date: date | None
    llm_value: int | None
    note: str | None


# ---- Company research (LLM) ----

class NewsItem(Base):
    headline: str = Field(description="Headline or short title of the item")
    date: str | None = Field(description="Publication date as given by the source, null if unknown")
    summary: str = Field(description="One or two sentences on what happened, using only what the search results say")
    url: str | None = Field(description="URL returned by web_search for this item; null if none")


class CultureSignal(Base):
    signal: str = Field(description="One specific observation about working there, from a search result")
    sentiment: Literal["positive", "negative", "mixed"] = Field(description="How the observation reflects on the employer")
    source_url: str | None = Field(description="URL returned by web_search; null if none")


class CompanyResearch(Base):
    company_summary: str = Field(description="Two or three sentences on what the company does, using only search results")
    industry: str | None = Field(description="Industry, null if the results do not say")
    size: str | None = Field(description="Employee count or size band, null if the results do not say; never guess")
    headquarters: str | None = Field(description="Headquarters location, null if the results do not say")
    website: str | None = Field(description="Official website URL, null if the results do not show it")
    recent_news: list[NewsItem] = Field(description="Recent news found in the results; [] if none")
    culture_signals: list[CultureSignal] = Field(description="Culture and employee-experience findings; [] if none")
    applicant_insights: list[str] = Field(description="Practical points for an applicant (hiring process, tech stack, co-op program); [] if none")
    concerns: list[str] = Field(description="Red flags or worries found in the results, e.g. layoffs; [] if none")
    sources: list[str] = Field(description="URLs actually returned by web_search; never invent one")
    confidence: Confidence = Field(description="low if results were thin or about a different company with a similar name")


# ---- Company research: stored ----

class ResearchRecord(Base):
    status: Literal["ok", "failed", "skipped"]
    error: str | None = None
    researched_at: datetime
    model: str | None = None
    queries: list[str] = []
    result: CompanyResearch | None = None


class JobRecord(Base):
    slug: str
    extracted_at: datetime
    today_used: date
    model: str
    posting: JobPosting
    age: AgeInfo
    source: SourceInfo
    research: ResearchRecord


# ---- Market: stored, computed in code ----

class SkillStat(Base):
    skill: str
    required_count: int
    preferred_count: int
    postings_pct: float


class MarketStats(Base):
    posting_count: int
    skills: list[SkillStat]
    soft_skills: list[SkillStat]
    seniority_counts: dict[str, int]
    remote_counts: dict[str, int]
    employment_type_counts: dict[str, int]
    experience_years: dict[str, float | None]
    education: list[str]
    salary_by_currency: dict[str, dict]
    age_days: dict[str, float | None]
    companies: list[str]


# ---- Market: LLM ----

class EvidencedPoint(Base):
    point: str = Field(description="One specific finding about the market")
    evidence_slugs: list[str] = Field(description="Slugs of the postings that support the point, copied from the input; never invent one")


class MarketInsights(Base):
    executive_summary: str = Field(description="Three to five sentences on what this set of postings says about the market")
    skill_clusters: list[EvidencedPoint] = Field(description="Groups of skills that appear together, each with the postings that show it")
    experience_education_patterns: str = Field(description="What the postings ask for in experience and education, using the stats given")
    salary_observations: str = Field(description="What salary data exists and how thin it is; say so if few postings list pay")
    role_patterns: list[EvidencedPoint] = Field(description="Recurring role shapes or titles, with evidence")
    responsibility_themes: list[str] = Field(description="Duties that recur across postings")
    trends: list[EvidencedPoint] = Field(description="Directions visible in the postings (tools, practices), with evidence; no trend without postings behind it")
    culture_expectations: list[EvidencedPoint] = Field(description="Working-style expectations the postings share, with evidence")
    company_landscape: str = Field(description="What kinds of employers are hiring, from the company list and research")
    advice_for_applicants: list[str] = Field(description="Concrete advice that follows from the findings above")


# ---- Market: stored ----

class PostingRef(Base):
    slug: str
    title: str
    company: str | None


class MarketAnalysis(Base):
    generated_at: datetime
    source_fingerprint: str
    postings: list[PostingRef]
    stats: MarketStats
    insights: MarketInsights | None
    insights_error: str | None = None
    models: dict[str, str]
    cost_usd: float


# ---- Resume (LLM) ----

class HardSkill(Base):
    name: str = Field(description="Skill or technology name, one short name")
    category: Literal["language", "framework", "library", "cloud", "database", "tool", "platform", "methodology", "other"] = Field(
        description="Best-fitting category"
    )
    listed_in_skills_section: bool = Field(description="true only if the resume's skills section lists it by name")
    evidence: str = Field(description="Where in the resume it appears, e.g. 'Project: Chat app' or 'Skills section'")


class SoftSkill(Base):
    skill: str = Field(description="Soft skill name")
    evidence: str = Field(description="The resume line or role that demonstrates it; do not list a soft skill without evidence")


class Experience(Base):
    role: str = Field(description="Job title as written")
    organization: str = Field(description="Employer name as written")
    start: str | None = Field(description="Start date as written, null if not stated")
    end: str | None = Field(description="End date as written, 'Present' if current, null if not stated")
    duration_months: int | None = Field(description="Length in months if start and end allow it; null otherwise")
    responsibilities: list[str] = Field(description="Duties, one short phrase each; [] if none")
    achievements: list[str] = Field(description="Results with numbers or outcomes where the resume gives them; [] if none")
    technologies: list[str] = Field(description="Technologies named for this role; [] if none")


class Education(Base):
    credential: str = Field(description="Degree or diploma name as written")
    field: str | None = Field(description="Field of study, null if not stated")
    institution: str = Field(description="School name as written")
    end: str | None = Field(description="Graduation or expected date as written, null if not stated")
    status: Literal["completed", "in_progress", "not_listed"] = Field(description="not_listed if the resume does not make it clear")
    relevant_coursework: list[str] = Field(description="Courses the resume lists; [] if none")


class Certification(Base):
    name: str = Field(description="Certification name as written")
    issuer: str | None = Field(description="Issuing body, null if not stated")
    year: str | None = Field(description="Year as written, null if not stated")


class Project(Base):
    name: str = Field(description="Project name as written")
    description: str = Field(description="What it does, in the resume's own terms")
    technologies: list[str] = Field(description="Technologies named; [] if none")
    outcomes: list[str] = Field(description="Results the resume states; [] if none")


class ResumeData(Base):
    summary: str | None = Field(description="Resume summary or objective, null if none")
    hard_skills: list[HardSkill] = Field(description="Every technical skill the resume shows, listed or evidenced")
    soft_skills: list[SoftSkill] = Field(description="Soft skills with evidence from the resume")
    experience: list[Experience] = Field(description="Work history, most recent first; [] if none")
    education: list[Education] = Field(description="Education entries; [] if none")
    certifications: list[Certification] = Field(description="Certifications; [] if none")
    projects: list[Project] = Field(description="Projects; [] if none")
    keywords: list[str] = Field(description="Terms a recruiter would search for that appear in the resume")
    domain_expertise: list[str] = Field(description="Problem domains the candidate has worked in, e.g. web development; [] if none")
    total_experience_years: float | None = Field(description="Total professional experience in years, null if it cannot be worked out from dates")


class ResumeExtraction(ResumeData):
    candidate_name: str | None = Field(
        description="The candidate's full name, used only to scrub it from other fields and never stored; null if not found"
    )


# ---- Resume: stored ----

class ResumeSource(Base):
    file_name: str
    sha256: str
    type: Literal["pdf", "docx"]


class ResumeRecord(Base):
    source: ResumeSource
    extracted_at: datetime
    model: str
    resume: ResumeData


# ---- Gap analysis (LLM) ----

class Strength(Base):
    item: str = Field(description="The strength, as a skill or experience")
    market_frequency: str = Field(description="How often the market asks for it, quoting the stats given, e.g. '7 of 10 postings'")
    resume_evidence: str = Field(description="Where the resume shows it")
    how_to_leverage: str = Field(description="How to present it to an employer")


class GapAction(Base):
    step: str = Field(description="One concrete thing to do")
    resource: str | None = Field(description="Name of a course, doc or tool, null if none")
    url: str | None = Field(description="Only a URL returned by web_search; null otherwise, never from memory")
    estimated_time: str = Field(description="Realistic time, e.g. '2 weekends'")
    cost: str | None = Field(description="Cost such as 'free' or '$20', null if unknown")


class Gap(Base):
    gap: str = Field(description="What is missing")
    category: Literal["hard_skill", "soft_skill", "experience", "education", "certification", "keyword"] = Field(description="Kind of gap")
    market_frequency: str = Field(description="How often the market asks for it, quoting the stats given")
    demand: Confidence = Field(description="high, medium or low demand, judged from the frequency")
    current_state: str = Field(description="What the resume shows today, including partial evidence")
    level: GapLevel = Field(description="quick_win (days), short_term (weeks), medium_term (months), long_term (a year or more)")
    why_this_level: str = Field(description="Why it takes that long")
    actions: list[GapAction] = Field(description="Steps to close the gap, in order")


class UniqueValue(Base):
    asset: str = Field(description="Something in the resume that few applicants have")
    why_it_differentiates: str = Field(description="Why it stands out for these postings")
    how_to_present: str = Field(description="How to put it forward")


class GapAnalysis(Base):
    summary: str = Field(description="Three to five sentences on where the candidate stands against the market")
    strengths: list[Strength] = Field(description="Market-relevant strengths backed by resume evidence")
    gaps: list[Gap] = Field(description="Gaps, ordered by demand; each must appear in the market stats or postings")
    unique_value: list[UniqueValue] = Field(description="Differentiators; [] if the resume shows none")
    priority_plan: list[str] = Field(description="Ordered steps, quick wins first")


# ---- Gap analysis: stored ----

class MatchRow(Base):
    skill: str
    postings_pct: float
    status: Literal["listed", "evidenced_not_listed", "absent"]


class GapAnalysisRecord(Base):
    generated_at: datetime
    resume_sha256: str
    market_fingerprint: str
    model: str
    queries: list[str]
    match_table: list[MatchRow]
    analysis: GapAnalysis
    cost_usd: float


# ---- Legitimacy (LLM) ----

class LegitimacySignal(Base):
    type: Literal["red", "green"] = Field(description="red raises concern, green reduces it")
    severity: Severity = Field(description="critical: alone makes the posting unsafe. major: strong concern. minor: weak signal")
    category: Literal[
        "pii_request", "payment_request", "web_presence", "domain_age", "email_domain", "careers_page",
        "salary_vs_market", "description_quality", "reviews", "contact_channel", "prompt_injection", "other",
    ] = Field(description="What the signal is about")
    finding: str = Field(description="What was found, in one sentence")
    evidence: str = Field(description="Quote from the posting or from a tool result that shows it")
    source: Literal["posting_text", "web_search", "whois", "market_data"] = Field(description="Where the evidence came from")
    source_url: str | None = Field(description="URL returned by web_search; null otherwise")


class LegitimacyAssessment(Base):
    verdict: Verdict = Field(description="green: no real concern. yellow: verify before applying. red: do not apply or share details")
    confidence: Confidence = Field(description="low if few checks completed")
    summary: str = Field(description="Two or three sentences on why this verdict")
    signals: list[LegitimacySignal] = Field(description="Every red and green signal found, each backed by evidence")
    checks_not_completed: list[str] = Field(description="Checks that failed or were skipped, e.g. 'WHOIS lookup failed'; [] if all ran")
    recommendation: str = Field(description="What to do about this posting")
    safe_next_steps: list[str] = Field(description="Concrete ways to verify the employer independently")


# ---- Legitimacy: stored ----

class DomainCandidate(Base):
    domain: str
    label: Literal["company", "free_mail", "job_board_or_ats", "other"]
    seen_in: str


class ToolCallRecord(Base):
    name: str
    arguments: dict
    summary: str


class LegitimacyResult(Base):
    assessment: LegitimacyAssessment | None
    final_verdict: Verdict
    rule_escalations: list[str] = []
    prechecks: list[str] = []
    domains: list[DomainCandidate] = []
    salary_check: str = ""
    tool_calls: list[ToolCallRecord] = []
    error: str | None = None


# ---- Fit (LLM) ----

class RequirementAssessment(Base):
    requirement_id: str = Field(description="The id of the requirement, copied exactly from the input")
    status: Literal["met", "partial", "missing"] = Field(description="met: clear resume evidence. partial: related or weaker evidence. missing: none")
    resume_evidence: str | None = Field(description="Quote or location in the resume; null when missing")
    note: str = Field(description="One sentence explaining the status")


class FitClassification(Base):
    assessments: list[RequirementAssessment] = Field(description="Exactly one entry per requirement id given")
    transferable_strengths: list[str] = Field(description="Resume strengths that help even though they match no listed requirement; [] if none")
    summary: str = Field(description="Two or three sentences on the match; do not state a score")


# ---- Fit: stored ----

class Requirement(Base):
    id: str
    kind: Literal["required_skill", "preferred_skill", "experience", "education"]
    text: str
    weight: float


class ScoredRequirement(Base):
    requirement: Requirement
    status: Literal["met", "partial", "missing", "unassessed"]
    resume_evidence: str | None
    note: str
    earned: float
    possible: float


class FitAssessment(Base):
    score: int
    band: Literal["strong", "good", "stretch", "growth"]
    band_message: str
    rows: list[ScoredRequirement]
    breakdown: dict[str, dict[str, float]]
    transferable_strengths: list[str]
    summary: str


# ---- Advice (LLM) ----

class ResumeEdit(Base):
    section: Literal["summary", "skills", "experience", "projects", "education", "other"] = Field(description="Resume section to change")
    change: str = Field(description="What to change")
    reason: str = Field(description="Why this posting calls for it")
    example_wording: str | None = Field(description="Sample text using only facts already in the resume; null if none")


class CoverLetterPoint(Base):
    point: str = Field(description="A point to make")
    supporting_evidence: str = Field(description="The resume fact that backs it")


class GapFraming(Base):
    gap: str = Field(description="A gap the letter should address")
    framing: str = Field(description="Honest way to address it without claiming skills the resume lacks")


class CompanyAngle(Base):
    angle: str = Field(description="Something about the company worth mentioning")
    source: str | None = Field(description="Where it came from, a URL returned by search or 'posting'; null if unknown")


class CoverLetterGuidance(Base):
    opening_hook: str = Field(description="A specific opening line idea tied to the company or role")
    emphasize: list[CoverLetterPoint] = Field(description="Points to lead with")
    address_gaps: list[GapFraming] = Field(description="Gaps to address; [] if none matter")
    company_angles: list[CompanyAngle] = Field(description="Company-specific details to mention; [] if none were found")
    tone_notes: str = Field(description="Tone and length advice")


class InterviewQuestion(Base):
    question: str = Field(description="A likely interview question")
    type: Literal["technical", "behavioral", "company", "role"] = Field(description="Kind of question")
    why_likely: str = Field(description="What in the posting makes it likely")
    answer_strategy: str = Field(description="How to answer using the resume's real experience")


class BrushUp(Base):
    skill: str = Field(description="Skill to revise before the interview")
    why: str = Field(description="Why it matters for this role")
    quick_prep: str = Field(description="A short prep step")


class TalkingPoint(Base):
    their_need: str = Field(description="What the posting asks for")
    your_experience: str = Field(description="The resume experience that answers it")


class InterviewPrep(Base):
    likely_questions: list[InterviewQuestion] = Field(description="Likely questions, most probable first")
    brush_up: list[BrushUp] = Field(description="Topics to refresh; [] if none")
    company_research_todo: list[str] = Field(description="Things to learn about the company before the interview")
    talking_points: list[TalkingPoint] = Field(description="Posting needs paired with resume experience")


class ApplicationAdvice(Base):
    fit_narrative: str = Field(description="Two or three sentences on how to position this candidate for the role")
    resume_adaptation: list[ResumeEdit] = Field(description="Edits to tailor the resume; never suggest adding skills the candidate lacks")
    cover_letter: CoverLetterGuidance = Field(description="Guidance for the cover letter")
    interview_prep: InterviewPrep = Field(description="Interview preparation")


# ---- Phase 3: stored ----

class ApplicationReport(Base):
    generated_at: datetime
    posting: JobRecord
    legitimacy: LegitimacyResult | None
    fit: FitAssessment | None
    advice: ApplicationAdvice | None
    warnings: list[str] = []
    cost_usd: float
    models: dict[str, str]


LLM_MODELS = [JobPosting, CompanyResearch, MarketInsights, ResumeExtraction, GapAnalysis,
              LegitimacyAssessment, FitClassification, ApplicationAdvice]


def strict_schema(model_cls):
    """JSON schema for a strict response_format.

    Strict mode needs every property listed in "required" and additionalProperties
    false on every object. Several OpenRouter providers also handle $ref unevenly,
    so $defs are inlined to avoid provider-specific failures.
    """
    schema = model_cls.model_json_schema()
    defs = schema.pop("$defs", {})

    def clean(node):
        if isinstance(node, list):
            return [clean(item) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            target = defs[node["$ref"].rsplit("/", 1)[-1]]
            # Keep sibling keys such as a field description; they win over the definition's.
            node = {**target, **{k: v for k, v in node.items() if k != "$ref"}}
        out = {}
        for key, value in node.items():
            if key in ("title", "default"):
                continue
            if key == "properties":
                # Keys here are field names, not schema keywords (JobPosting has a field called "title").
                out[key] = {name: clean(sub) for name, sub in value.items()}
            else:
                out[key] = clean(value)
        if "properties" in out:
            out["additionalProperties"] = False
            out["required"] = list(out["properties"])
        return out

    return clean(schema)


if __name__ == "__main__":
    def check(node, name):
        if isinstance(node, list):
            for item in node:
                check(item, name)
        elif isinstance(node, dict):
            for banned in ("$ref", "$defs", "title", "default", "format"):
                assert banned not in node, f"{name}: {banned!r} in {node}"
            if "properties" in node:
                assert node.get("additionalProperties") is False, f"{name}: additionalProperties"
                assert node["required"] == list(node["properties"]), f"{name}: required"
                for sub in node["properties"].values():
                    check(sub, name)
            for key, value in node.items():
                if key != "properties":
                    check(value, name)

    for cls in LLM_MODELS:
        built = strict_schema(cls)
        check(built, cls.__name__)
        print(f"{cls.__name__}: {len(built['properties'])} properties")
    print("schemas OK")
