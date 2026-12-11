"""Paths, models and limits shared by all three phases."""
import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROMPTS_DIR = ROOT / "src" / "prompts"
INPUT_DIR = ROOT / "input"
JOBS_INPUT_DIR = INPUT_DIR / "jobs"
RESUME_INPUT_DIR = INPUT_DIR / "resume"
ADVISE_INPUT_DIR = INPUT_DIR / "advise"

# Tiered by how hard the task is. Extraction is copying fields out of one
# document, so the cheapest model with strict structured outputs does it. The
# tool loops need a model that decides when to search. Synthesis (market
# insights, gap triage, fit, advice) reads everything at once and has to judge,
# so it gets the strongest model, called once per run.
EXTRACT_MODEL = "deepseek/deepseek-v4.1-flash-1017"
AGENT_MODEL = "deepseek/deepseek-v4.1-flash-1017"
SYNTH_MODEL = "google/gemini-3.6-flash"

# DeepSeek v4.1 Flash reasons by default. On the extraction bake-off its
# default effort spent all 4,000 output tokens thinking and was cut off; "low"
# returned the same fields in 834 tokens (3.8s, $0.0007). Synthesis keeps the
# model's default effort.
EXTRACT_REASONING = {"effort": "low"}
AGENT_REASONING = {"effort": "low"}

REQUEST_TIMEOUT_SECONDS = 180
MAX_RETRIES = 4

# Even at low effort, some DeepSeek runs reason past 4,000 tokens before
# answering (seen twice on the same posting that another run finished in 834).
# A cut-off call is paid for and thrown away, so the limit has room.
EXTRACT_MAX_TOKENS = 8000
AGENT_MAX_TOKENS = 4000
SYNTH_MAX_TOKENS = 8000

# Characters, not tokens. A long posting is ~12k characters; anything past 30k
# is job-board noise (similar jobs, footers).
MAX_DOC_CHARS = 30_000

# Tool loops: every tool result is re-sent on each later request, so rounds
# cost tokens fast. Calls are capped separately because one round can hold
# several parallel calls.
RESEARCH_MAX_ROUNDS, RESEARCH_MAX_TOOL_CALLS = 4, 6
GAP_MAX_ROUNDS, GAP_MAX_TOOL_CALLS = 6, 10
LEGIT_MAX_ROUNDS, LEGIT_MAX_TOOL_CALLS = 6, 10

# Per-run spending ceilings in USD. A run that reaches its ceiling stops
# calling models and writes what it has. Override with --max-cost.
MAX_COST = {"market": 1.00, "resume": 0.30, "advise": 0.30}

SEARCH_RESULTS = 5
SEARCH_EXCERPT_CHARS = 600

# Fit score. Experience counts double because it is the requirement co-op
# postings filter on first; preferred skills are capped so a long wish list
# can't drag a candidate who meets every requirement below "strong".
FIT_WEIGHTS = {"required_skill": 1.0, "preferred_skill": 0.5, "experience": 2.0, "education": 1.0}
FIT_PREFERRED_CAP = 0.25
FIT_CREDIT = {"met": 1.0, "partial": 0.5, "missing": 0.0}
FIT_BANDS = [
    (75, "strong", "Strong fit: apply."),
    (50, "good", "Good fit: apply, and lead with the strengths below."),
    (30, "stretch", "Stretch: worth applying if the role excites you. Use the positioning advice below."),
    (0, "growth", "Growth target: a real gap today, with a concrete path to close it. Applying anyway costs little."),
]


def today():
    """Today's date, or JOBSEARCH_TODAY so eval runs can be repeated on the same date."""
    pinned = os.getenv("JOBSEARCH_TODAY")
    return date.fromisoformat(pinned) if pinned else date.today()


@dataclass(frozen=True)
class Paths:
    jobs_dir: Path
    resume_json: Path
    market_json: Path
    gap_json: Path
    advice_dir: Path
    run_log: Path
    market_md: Path
    gap_md: Path
    report_html: Path


def output_paths(mock=False):
    """The mandatory output layout, or the same layout under .mock-out/ for --mock runs."""
    base = ROOT / ".mock-out" if mock else ROOT
    data, reports = base / "data", base / "reports"
    return Paths(
        jobs_dir=data / "jobs",
        resume_json=data / "resume" / "resume.json",
        market_json=data / "analysis" / "market-analysis.json",
        gap_json=data / "analysis" / "gap-analysis.json",
        advice_dir=data / "advice",
        run_log=data / "run-log.jsonl",
        market_md=reports / "market-analysis.md",
        gap_md=reports / "gap-analysis.md",
        report_html=reports / "application-report.html",
    )
