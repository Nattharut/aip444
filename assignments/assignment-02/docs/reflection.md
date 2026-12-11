# Reflection

## Workflows, agents, or a hybrid?

A hybrid. Each phase is a fixed pipeline in Python, with an agent only at the steps where the next action depends on what was found.

- **Phase 1** is a workflow: read PDF, extract with a strict schema, research the company, save. The one agent is the company research step (DeepSeek with `web_search`, up to 4 rounds and 6 calls), because how many searches a company needs depends on the company. A well-known employer like Amazon needed 5 searches to hit high confidence, while a small one like Nexus Energy came back medium after 6. The market analysis is a single synthesis call over statistics computed in code.
- **Phase 2** is a workflow with one agent: the gap analysis agent searches for courses and certifications before Gemini writes the triage.
- **Phase 3** is the most hybrid. The order is fixed: extract, research, legitimacy, fit, advice, HTML. Legitimacy is an agent with `whois_lookup` and `web_search`, because deciding which domain to look up, or whether to search the company's own careers site, depends on the posting. Fit scoring is deliberately not an agent: the model only labels each requirement met, partial or missing, and code computes the number.

What pushed me this way:
- **Reproducibility.** Anything code can decide, code decides: posting age, salary maths, skill counts, the fit score, and the verdict rules.
- **Cost.** Every tool result is re-sent on every later request, so the agents have hard caps on rounds and calls.
- **Assignment 1 lesson.** Models skipped tools when the tools and the final JSON schema were in the same request. So every agent here runs in two phases: a tool loop with no schema, then one strict structured call with no tools. That also let the cheap model do the searching and a stronger model write the final answer.

Assignment 1 was the deciding factor. Once I had seen models answer without calling a single tool, I stopped treating "agent" as the default and gave tools only to steps where the next search depends on the last result. Everything else is a plain function call, which is easier to test, cheaper, and gives the same answer twice.

## Prompt choices that improved extraction consistency

- **Give the model the date facts it needs, then do the maths in code.** The prompt includes today's date and the PDF's capture date. The model only returns the relative phrase ("Reposted 1 week ago") or an absolute date, and `compute_age` in `extract.py` works out the age. Both spot-check postings got the right age (7 and 30 days).
- **Verbatim fields are checked against the PDF.** `posting_date_evidence`, `salary.raw_text` and `sensitive_info_requested` must be copied exactly. Code nulls them if they are not a substring of the PDF text, which stops invented quotes.
- **Explicit null rules per field.** For example, "currency null if the posting does not write it". BDO's "$51,000-$78,000" came back with currency null instead of a guessed CAD.
- **One technology per item, with short names.** For example, "AWS/GCP" becomes two items and "React.js" becomes "React". A small alias map (`skills.py`) then merges "Node", "NodeJS" and "Node.js".
- **Reasoning effort "low" on DeepSeek.** At its default effort it used the whole 4,000-token budget thinking and was cut off. At "low" the same extraction took 834 tokens.

What still varies: "either/or" lists become all-required, and which LinkedIn label wins (the "Full-time" tag or the body's "Co-op") changes from posting to posting. Both are in `eval/failure-analysis.md`.

## Legitimacy agent design

Three layers:
1. **Code first.** Regex prechecks run before the agent: SIN, banking details, copy of ID, date of birth, fees, Telegram/WhatsApp interviews, and text aimed at AI tools. A labelled list of the domains in the posting (company, free mail, job board) and a pay comparison against the Phase 1 market data go in too. The agent starts with these facts instead of having to notice them.
2. **The agent investigates.** DeepSeek with `whois_lookup` and `web_search`, up to 6 rounds and 10 calls. Gemini then writes the verdict, and every signal must quote evidence from the posting or a tool result. Links that no tool returned are removed.
3. **Rules in code that only escalate:**
   - a critical red flag, or two major ones, gives red
   - one major flag gives at least yellow
   - no successful search, or no confirmed web presence, gives at least yellow

Signals I prioritized, and why:
- **Requests for personal documents or money before an offer.** These are the clearest scam signs in Canadian job fraud, and cheap to detect.
- **Domain age.** A company domain registered recently, or not at all, is hard for a scammer to fake.
- **Free-mail contacts and chat-app interviews.**
- **Whether the posting exists on the company's own site.**

Pay that is too high counts as only a minor signal, because co-op pay varies a lot.

Limitations:
- **The escalate-only rule misfired once.** It trusted one extracted field and put a fraud banner on a real Tetra Tech posting, even though the agent had said green. It now needs a regex match as well. Details are in `eval/legitimacy-check.md`.
- **WHOIS fails on some country domains** (python-whois could not parse a .co.uk lookup) and on privacy-protected records.
- **The agent cannot tell a real recruiter at a real company from an impersonator** using that company's name on a job board. It can only check the posting against the company's own site.
- **The pay check compares against the market maximum, not the median.** So the fake posting's $55 an hour looked only 1.13x the market, because Amazon's annual salary converts to $48.47 an hour.

## Models and cost

| Job | Model |
| :-- | :-- |
| Extraction (postings, resume) | `deepseek/deepseek-v4.1-flash-1017`, reasoning effort low |
| Tool loops (research, gap, legitimacy) | `deepseek/deepseek-v4.1-flash-1017`, reasoning effort low |
| Synthesis (market insights, gap triage, legitimacy verdict, fit labels, advice) | `google/gemini-3.6-flash` |

I ran a bake-off on one posting before choosing:
- **DeepSeek:** $0.0025, including one retry after a cut-off.
- **Gemini 3.6 Flash:** $0.0079, with nearly the same fields.
- **Claude Haiku 5.5:** never ran. OpenRouter returned 404 "No endpoints found that can handle the requested parameters", because it had no provider that supports strict structured outputs with `require_parameters`.

Extraction runs once per posting and is mostly copying, so the cheapest model with strict schemas won. Gemini is used once per step, where one call reads everything and has to judge.

Real costs from `data/run-log.jsonl`:

| Run | Cost |
| :-- | :-- |
| Phase 1, 8 postings (45 requests, 40 searches) | $0.077 |
| Phase 2 | $0.035, then $0.027 and $0.069 on two re-runs (the resume parse was reused; the last one paid twice for a cut-off Gemini call) |
| Phase 3, per posting | $0.051 to $0.072 (10 to 12 requests, 5 to 9 searches, 1 WHOIS) |

Development and tests cost about $0.64. Recording the demo video added $0.149 (Phase 1 with one new posting $0.042, Phase 2 $0.041, Phase 3 $0.065), so the whole assignment cost about $0.79. Each phase also has a cost ceiling in code: $1.00 for Phase 1, $0.30 for Phases 2 and 3, adjustable with `--max-cost`.

## Coding agent process for Phase 3

**Agent.** Claude Code, with the main session on Claude Opus 5.5. It handed three well-specified modules to Sonnet 5.5 subagents: `tools/whois_lookup.py`, `tools/web_search.py` and `report_html.py`. Claude Code wrote the other phases too; this section covers Phase 3 because the assignment asks about it.

**Initial instructions.** My request was one line: complete assignment 2 following the spec, use agents to gather the requirements, and use different models depending on task complexity. Claude Code read the spec and asked me about inputs, budget, and how much of the writing I wanted drafted. It then wrote a plan, which I approved. For Phase 3 the plan fixed:
- the pipeline order
- the legitimacy agent's two tools
- escalate-only verdict rules
- a fit score computed in code from met/partial/missing labels
- a deterministic HTML renderer with `--from-json` re-rendering
- a `--mock` mode for free end-to-end tests

**Iterations.** About seven rounds from first code to the state it is in now:
1. **WHOIS tool (subagent).** The Sonnet subagent wrote it. In testing, a .co.uk domain failed inside python-whois (now returned as a graceful error), and tetratech.com showed "Identity Protection Service" as the organization, which was added to the privacy pattern.
2. **Review of the WHOIS tool.** "Organization: redacted" was wrong when the field was simply missing (google.com). The wording became "not shown (redacted by a privacy service or not published)".
3. **First full build.** The legitimacy, fit, advice and CLI modules were written, then run end to end in `--mock` mode. All 7 prechecks fired on the fake posting.
4. **First real legitimacy run on the fake posting** ($0.023). It returned red with 8 signals and showed three problems:
   - the legitimacy code got the posting text through a `getattr` hack, so the signature was changed to pass it explicitly
   - the "don't discourage the candidate" guard would have fought correct fraud advice, so it is now skipped when the verdict is red
   - extraction was cut off at 4,000 tokens even at low reasoning effort, so the limit went to 8,000
5. **The four evaluation runs.** The Tetra Tech false red appeared, and the rule was changed to need a regex match. A search failed because the model sent the string "null" as a site filter, so `web_search.py` now handles that.
6. **Re-runs.** Tetra Tech came back green, and the Phase 2 re-run picked up a skill alias ("REST/JSON") that had made REST APIs look missing.
7. **Checking against the spec.** The gap triage had only 5 gaps, all quick wins or short-term, while the match table showed C#, Azure, Go, Spark and others as missing with no advice at all. The prompt now requires every absent skill in at least 25% of postings to be covered (related ones can share a gap) and asks for the honest level rather than the most encouraging one. The re-run produced 9 gaps: 4 quick wins, 2 short-term and 3 medium-term. I also added a third scoring run on a Stripe PhD machine learning internship so the bottom band is covered. It scored 13 (growth) and exposed a new weakness: the advice treats a hard eligibility requirement like a PhD the same as a flexible one.

**What I had to fix by hand or redirect.** I did not edit the code by hand. My corrections were about direction and review, and they mattered more than any single line of code:
- **Inputs.** The agent's first shortlist came from a LinkedIn search and included Summer 2027 and 16-month roles. I am only available January to April 2027, so I pointed it to my own application history. It re-checked the list and replaced four postings. Without that, the market analysis would have described a market I cannot apply to, which defeats the point of the tool.
- **Real data.** I pointed it to my actual master resume instead of a test file, so the gap analysis and fit scores ran on true information.
- **Cost gates.** I set a $3 budget and approved each paid phase run separately, so the agent had to state the expected cost before every real run. The total came to about $0.79, including $0.15 for the demo recording.
- **Ownership of judgment.** I had it leave every opinion in the evaluation files to me and ask for them directly, so the evals record my assessment, not the model's view of its own work.
- **Privacy.** I decided the scrubbed resume data could be committed and the raw PDFs could not.

The worst bug, the Tetra Tech false red, was found by reading evaluation output, not code. It would have passed every mock test, which is the strongest argument I have for running real evaluations before trusting a pipeline like this.

**What the agent got right and wrong about the codebase.**

Right:
- It reused my own Assignment 1 patterns instead of inventing new ones: the `create()` retry loop, the cost tracking from OpenRouter's usage field, strict Pydantic models with `extra="forbid"`, and the two-phase tool loop.
- It kept prompts in Markdown files with `{{PLACEHOLDERS}}`.

Wrong:
- Its first token limits were too low for a reasoning model.
- It trusted a single extracted field in a rule that could override the agent.
- The cover-letter prompt let the model claim an activity ("actively ... studying socket programming") that is not on the resume.

## Other AI tools

Besides Claude Code itself, I used three other AI tools:

- **Claude in Chrome (browser extension).** *Helped:* it searched LinkedIn for Toronto co-op postings and found replacements after Claude Code checked the first shortlist against my own application notes. That check showed four picks were Summer or 16-month terms I had already ruled out. *Had to correct or reject:* it could not save pages with Chrome's print dialog, so the posting PDFs are text copies of the LinkedIn pages, not visual prints. An earlier attempt to fetch LinkedIn's public pages directly was blocked by Claude Code's permission check, and it did not try to get around that.
- **Sonnet 5.5 subagent (README draft).** *Helped:* it produced a complete README from the code and real `--help` output in one pass. *Had to correct:* its debug-log example lines were made up, and its models table put the gap triage on the wrong model. Both were replaced with real lines from a run.
- **OpenRouter models inside the app.** *Helped:* DeepSeek's research briefs were useful, for example that BDO's role sits inside an accounting firm rather than a tech company. *Produced something wrong:* Gemini's Cisco cover letter had me saying I am "actively ... studying socket programming and TCP/IP", which my resume does not say.
