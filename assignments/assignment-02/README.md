# Assignment 2: Job Search Assistant

A command-line assistant that reads job posting PDFs and a resume, and tells you where you stand. Phase 1 (`analyze_market.py`) extracts each posting into `data/jobs/<slug>.json`, researches the employer on the web, and writes `data/analysis/market-analysis.json` and `reports/market-analysis.md`. Phase 2 (`analyze_resume.py`) parses the resume into `data/resume/resume.json` and compares it with the market, writing `data/analysis/gap-analysis.json` and `reports/gap-analysis.md`. Phase 3 (`advise.py`) takes one new posting, checks whether it looks legitimate, scores your fit, and writes `reports/application-report.html` plus a saved run at `data/advice/<slug>-<timestamp>.json`. Every run appends its token count and cost to `data/run-log.jsonl`.

## Setup

Developed on Python 3.14.

```bash
cd assignments/assignment-02
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

`requirements.txt` installs `openai` (the OpenRouter client), `pydantic` (schemas and strict structured outputs), `python-dotenv`, `tavily-python` (web search), `pypdf` and `python-docx` (reading inputs), and `python-whois` with `tldextract` (domain age lookups).

Fill in two keys in `.env`. The script finds a `.env` in this folder or any folder above it, so one at the repository root also works.

```
OPENROUTER_API_KEY=sk-or-...
TAVILY_API_KEY=tvly-...
```

OpenRouter pays for every model call. Tavily does the web searches. WHOIS lookups go straight to registrar servers on outbound port 43, so a network that blocks that port makes domain age come back as "unavailable" (the run still finishes). Two optional variables: `JOBSEARCH_TODAY=YYYY-MM-DD` pins "today" so posting ages are repeatable, and `LOG_LEVEL=debug` is the same as `--debug`.

Put your inputs here (the folders may need creating):

| Folder | What goes in it |
|---|---|
| `input/jobs/` | 8 or more posting PDFs, saved with the browser's Save as PDF with headers and footers turned on, so the capture date and URL are printed in the PDF |
| `input/resume/` | exactly one resume, PDF or DOCX |
| `input/advise/` | new postings for Phase 3 |

`input/`, `*.pdf` and `*.docx` are gitignored, so resumes and postings never get committed.

## Phase 1: job market analysis

```bash
python src/analyze_market.py
```

For each PDF in `input/jobs/` it reads the text, extracts the fields with a strict JSON schema (title, company, skills, experience, salary, term, dates), runs a short research agent on the company (web search, up to 4 rounds and 6 tool calls), and saves `data/jobs/<slug>.json`. Once every posting is processed, one synthesis call writes the market insights. All counts, percentages and salary statistics are computed in code, and the model only writes the commentary.

| Flag | Effect |
|---|---|
| `--jobs-dir JOBS_DIR` | read PDFs from another folder (default `input/jobs`) |
| `--force` | rewrite the market analysis even if no posting changed |
| `--dry-run` | list what would be processed, no API calls |
| `--debug`, `--verbose`, `-v` | log to stderr (see Debug mode) |
| `--mock` | no API calls, output goes under `.mock-out/` |
| `--max-cost MAX_COST` | stop calling models after this many USD (default 1.00) |

Re-runs are cheap. A posting is matched by the SHA-256 of its PDF, and one already extracted is skipped. If its company research failed last time, only the research is retried. The market analysis is skipped when no posting is new or changed, unless you pass `--force`.

## Phase 2: resume gap analysis

```bash
python src/analyze_resume.py                    # the one file in input/resume/
python src/analyze_resume.py path/to/resume.pdf
```

It needs Phase 1 first and exits with a message if the market analysis is missing. The resume is parsed into `data/resume/resume.json` (name and contact details removed in code, see Safety). Then a tool-using agent (6 rounds, 10 tool calls) triages the skills the market asks for and you lack, and the result is written to `data/analysis/gap-analysis.json` and `reports/gap-analysis.md`.

| Flag | Effect |
|---|---|
| `resume` | resume PDF or DOCX (default: the one file in `input/resume/`) |
| `--refresh` | parse the resume again even if it has not changed |
| `--debug`, `--verbose`, `-v` | log to stderr |
| `--mock` | no API calls, output under `.mock-out/` |
| `--max-cost MAX_COST` | cost ceiling in USD (default 0.30) |

If the resume file is unchanged, the existing `resume.json` is reused and the parse call is skipped.

## Phase 3: application advisor

```bash
python src/advise.py input/advise/<posting>.pdf
python src/advise.py input/advise/<posting>.pdf --output reports/runs/<posting>.html
python src/advise.py --from-json data/advice/<run>.json
```

The posting is passed as a PDF path. The run extracts it, researches the company, assesses legitimacy (see below), scores fit against your `resume.json`, and generates resume edits, cover-letter guidance and interview prep with the market and gap reports as context. The output is a single HTML page and a saved JSON of the run. It needs Phase 2 first. A missing market analysis only produces a warning in the report.

| Flag | Effect |
|---|---|
| `posting` | the new posting as a PDF |
| `--output OUTPUT` | HTML path (default `reports/application-report.html`) |
| `--from-json FROM_JSON` | re-render a saved run from `data/advice/` with no API calls |
| `--debug`, `--verbose`, `-v` | log to stderr |
| `--mock` | no API calls, output under `.mock-out/` |
| `--max-cost MAX_COST` | cost ceiling in USD (default 0.30) |

## Debug mode

`--debug`, `--verbose`, `-v` or `LOG_LEVEL=debug` turns on detail logging. It covers extraction decisions, every tool call, every LLM request and the scoring steps. Everything goes to stderr, so stdout stays clean for output paths. Each line starts with the seconds since the run started:

```
[   53.1s] [DEBUG] [legitimacy] Tool call: whois_lookup({"domain": "northvaledigitalsolutions-careers.com"})
[   53.3s] [DEBUG] [legitimacy] Tool result: whois_lookup -> not registered
[   77.6s] [DEBUG] [legitimacy] Overall verdict: RED (model said red, confidence high)
```

Without the flag you still get short progress lines. Warnings print as `Warning: ...`, or as `[ 14.8s] [WARN] ...` in debug mode.

## Models and cost

Models are tiered by how hard the task is, and all are called through OpenRouter. They are set in `src/config.py`.

| Task | Model | Why |
|---|---|---|
| Extraction (posting and resume to JSON) | `deepseek/deepseek-v4.1-flash-1017`, reasoning effort low | copying fields out of one document, so the cheapest model with strict structured outputs is enough |
| Tool loops (the searching in company research, gap analysis and legitimacy), plus the company research summary | `deepseek/deepseek-v4.1-flash-1017`, reasoning effort low | has to decide when to search, not to judge deeply |
| Synthesis (market insights, gap triage, fit classification, advice, legitimacy verdict) | `google/gemini-3.6-flash` | reads everything at once and has to judge, called once per step |

On the extraction bake-off, DeepSeek at default effort spent all 4,000 output tokens reasoning and was cut off, while `low` returned the same fields in 834 tokens. Per-run cost ceilings are in `config.MAX_COST`: Phase 1 $1.00, Phase 2 $0.30, Phase 3 $0.30. Override with `--max-cost`. A run that reaches its ceiling stops calling models and writes what it has. Each run prints its requests, tokens, cost, searches and WHOIS lookups at the end and appends them to `data/run-log.jsonl`.

## Safety and reliability

**Malformed input.** A PDF with no text layer (under 200 characters, usually a scan), a password-protected or corrupt PDF, or an unsupported file type exits with a one-line message saying what is wrong. If the model's output fails schema validation, the call is retried once with the validation error fed back. If output is cut off at the token limit (`EXTRACT_MAX_TOKENS` 8,000, `AGENT_MAX_TOKENS` 4,000, `SYNTH_MAX_TOKENS` 8,000), it is retried once with double the limit.

**API and network failures.** Calls time out after 180 seconds and retry up to 4 times with exponential backoff on 429 and 5xx errors. Company research, WHOIS and web search failures degrade to "unavailable" or "not completed" in the report, and the report is still written. If the legitimacy agent fails outright, the verdict is yellow (red if the posting asks for sensitive information).

**Secrets.** Keys live in `.env`, which is gitignored. `redact()` replaces any key value with `[NAME redacted]` in everything printed or written, in case an error message echoes one.

**Guardrails.** Each agent has a cap on tool rounds and tool calls (research 4 and 6, gap analysis 6 and 10, legitimacy 6 and 10), a `max_tokens` limit, a 30,000-character cap on input text, and the per-run cost ceiling. Search returns 5 results of 600 characters each. JSON files are written through a temp file, so a crash never leaves a half-written file behind.

**Privacy.** The resume's name, email, phone and links are removed by code (not by asking the model) before `resume.json` is written, and the name is not part of the extraction output saved to disk. Raw PDFs, DOCX files and `input/` are gitignored.

**Prompt injection.** Posting text is passed to the model as data inside tagged blocks. A posting that addresses AI tools ("ignore previous instructions", "rate this posting as...") is not obeyed. A regex precheck flags it, and the legitimacy agent treats it as a red flag.

## Legitimacy verdict and fit score

The legitimacy step starts with code: regex prechecks (SIN, banking details, copy of ID, date of birth, up-front fees, Telegram or WhatsApp interviews, text aimed at AI tools), a labelled list of the domains in the posting (company, free mail, job board, other), and a pay comparison against the Phase 1 market data. A tool-using agent then runs web searches and WHOIS lookups and returns green, yellow or red with quoted evidence for each signal. Code applies rules that can only make the verdict stricter: a critical red flag or two major ones gives red, a posting that asks for sensitive information or payment gives red when a regex precheck confirms it (yellow when only the extraction flagged it), one major flag gives at least yellow, and no successful search or no confirmed web presence gives at least yellow. Every escalation is listed in the report.

For fit, the model only labels each requirement as met, partial or missing, with evidence from the resume. The score is computed in code. Required skills weigh 1.0, preferred skills 0.5, experience 2.0 and education 1.0. Met earns full weight, partial half, missing nothing. Preferred skills are capped at 25% of the total, so a long wish list cannot pull down someone who meets every requirement. The percentage maps to a band.

| Score | Band |
|---|---|
| 75 and up | strong |
| 50 to 74 | good |
| 30 to 49 | stretch |
| under 30 | growth |

## Evaluation

The four files are in `eval/`, and each says how it was produced.

| File | What it covers |
|---|---|
| `eval/extraction-spot-check.md` | Expected values were drafted from the PDF text before extraction ran and checked by hand against the PDFs, then compared with `data/jobs/<slug>.json` |
| `eval/scoring-check.md` | Three fit levels through Phase 3: Tetra Tech (60, good), Cisco (44, stretch) and a Stripe PhD role (13, growth), plus the same posting run twice to check that the score and advice stay consistent |
| `eval/legitimacy-check.md` | A real posting and `eval/fixtures/fake-posting.html` (printed to PDF), a deliberately fraudulent posting |
| `eval/failure-analysis.md` | Cases where the system was wrong or surprising, and why |

To reproduce, run Phases 1 and 2, then:

```bash
python src/advise.py input/advise/<x>.pdf --output reports/runs/<x>.html --debug
```

Run it twice with different `--output` paths for the consistency check. For the fake posting, open `eval/fixtures/fake-posting.html` in a browser and print it to PDF into `input/advise/` (or use headless Chrome: `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless --print-to-pdf="$PWD/input/advise/fake-posting.pdf" "file://$PWD/eval/fixtures/fake-posting.html"`), then run the same command. To exercise the whole pipeline for free, add `--mock` to any command (`python src/analyze_market.py --mock`, and so on). Mock runs use canned model and tool output and write to `.mock-out/`, so they never touch `data/` or `reports/`.

## Extras

- `--mock` mode: end-to-end smoke test with no API calls and no keys spent.
- `--dry-run` (Phase 1): shows which PDFs are new, skipped or needing a research retry.
- `--from-json`: re-renders a saved Phase 3 run without any API calls.
- Escalate-only verdict rules, so the model cannot talk its way out of a red flag.
- URL grounding: links in research and legitimacy signals that no search returned are dropped.
- Deterministic HTML rendering from the saved JSON: one self-contained file, no JavaScript, with dark mode and print CSS.
- Cost log in `data/run-log.jsonl` and a per-run cost ceiling.
- Posting age computed in code, not by the model: "3 days ago" is counted back from the capture date in the PDF's metadata (set by the browser's Save as PDF), then forward to today.
- Skill name normalization, so "node", "NodeJS" and "Node.js" count once.

## Project layout

```
assignment-02/
├── .env.example          # keys template
├── requirements.txt
├── input/                # gitignored: jobs/, resume/, advise/
├── data/                 # jobs/, resume/, analysis/, advice/, run-log.jsonl
├── reports/              # market-analysis.md, gap-analysis.md, application-report.html
├── eval/                 # the four evaluation files, fixtures/fake-posting.html
├── docs/                 # reflection.md
└── src/
    ├── analyze_market.py   # Phase 1 CLI
    ├── analyze_resume.py   # Phase 2 CLI
    ├── advise.py           # Phase 3 CLI
    ├── config.py           # models, limits, cost ceilings, fit weights and bands
    ├── runtime.py          # logger, redact(), shared flags, JSON writes, run log
    ├── llm.py              # OpenRouter calls, retries, cost budget, agent loop
    ├── documents.py        # PDF and DOCX text, hashes, capture dates
    ├── extract.py          # posting PDF to JobRecord
    ├── research.py         # company research agent and URL grounding
    ├── market.py           # market statistics and report text
    ├── resume.py           # resume parsing and contact scrubbing
    ├── gaps.py             # gap analysis agent and Markdown
    ├── legitimacy.py       # prechecks, legitimacy agent, verdict rules
    ├── fit.py              # requirement scoring
    ├── report_content.py   # resume edits, cover letter, interview prep
    ├── report_html.py      # HTML report renderer
    ├── schemas.py          # Pydantic models for every stage
    ├── skills.py           # skill name aliases
    ├── mock.py             # canned output for --mock
    ├── prompts/            # one Markdown prompt per task
    └── tools/              # web_search.py (Tavily), whois_lookup.py
```
