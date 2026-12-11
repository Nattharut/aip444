# Failure Analysis and Overall Observations

Everything below happened in real runs on 2026-12-09: Phase 1 on 8 postings, Phase 2 on my resume, and four Phase 3 runs (Tetra Tech twice, Cisco, the fake posting). The logs are the `--debug` output of those runs.

## 1. A code rule overrode a correct legitimacy verdict (fixed)

**What happened.** Tetra Tech's legitimacy agent did a good job:
- WHOIS showed tetratech.com registered in 1995.
- It found the posting on the company's own site and on its Taleo applicant site.
- It returned green with high confidence.

The final verdict was red anyway, and the report opened with a fraud banner. The extractor had copied "(A copy of a valid work permit may be required.)" into `sensitive_info_requested`, and a rule in `apply_verdict_rules` turned any extracted request into red.

**Why.** I built the rules to be escalate-only, so a model could not talk its way out of a SIN request. That rule trusted one extracted field with no second source. The extraction prompt already excluded "background checks may be required" but not work-permit wording, so one cheap model's reading of one sentence decided the verdict.

**Fix (done).**
- The extraction prompt now names work-authorization and post-offer checks as eligibility conditions. Two fresh extractions of the same PDF came back empty.
- The rule now needs a matching regex precheck (SIN, banking, ID copy, date of birth, fee) before it can force red. Otherwise it raises the verdict to yellow at most.

Replaying the new rule on the saved runs keeps the fake posting red and Cisco green, and moves Tetra Tech to yellow even with the old extraction. A third real Tetra Tech run after the fix came back green with no rule escalations.

## 2. The same posting scored 54, then 65

**What happened.** Tetra Tech run twice gave 54 and 65, and a third run after the legitimacy fix gave 60. All three were "good", with the same recommendation (details in `eval/scoring-check.md`).

**Why.** Phase 3 extracts the posting again on every run, and the requirement list changed between runs:
- OpenAI API moved from required to preferred.
- VBA became "Visual Basic".
- A new required skill, "state management", appeared.

On top of that, the classifier marked C# and ASP.NET Core "missing" once and "partial" the other time, even at temperature 0. Run 2 earned 1.5 more required-skill points (5 of 9 against 3.5 of 9). The relabelling of C# and ASP.NET Core accounts for 1.0 of that, and the new "state management" requirement (partial) for the other 0.5.

**What I would change.** Cache the Phase 3 extraction by the PDF's SHA-256, the way Phase 1 already reuses `data/jobs/*.json`, so repeat runs score the same requirement list. The partial-versus-missing call for a related skill (C# when you know Java) needs a written rule in the fit prompt, for example "partial only if the resume shows the same kind of work in a close technology".

## 3. "Either/or" skill lists become "all required"

**What happened.** In the extraction spot-check, "React or Angular" came out as two required skills, and "one or more programming languages such as Python, Go, TypeScript, or JavaScript" came out as four. BDO's "exposure to GenAI (Azure OpenAI - python)" made Python a requirement.

**Why.** The schema has only two buckets, required and preferred, and the prompt says "if the posting makes no such distinction, every skill is required". "One of these" has no place to go, so it lands in required.

**Impact.** The Phase 1 skill counts are per posting. Go and TypeScript each get an extra "required" count from one posting that would accept any of four languages. The same thing explains part of the "AWS in 6 of 8 postings" result: most of those say "AWS, Azure or GCP".

**What I would change.** Add an `any_of` list of skill groups to the schema and count a group once in the statistics.

## 4. The cover letter advice invented something the candidate is doing

**What happened.** For Cisco, the cover letter's gap framing says "I am actively broadening my networking foundation by studying socket programming and TCP/IP protocol architectures." Nothing on the resume says that.

**Why.** The advice prompt asks for honest framing of gaps, and the model filled the "how I am closing this gap" slot with a plausible activity. The "don't discourage" guard in `report_content.py` only checks for discouraging language, not for invented claims.

**What I would change.** Require gap framing to be either a fact from the resume or a plan worded as a plan ("I plan to..."). Add a check that flags present-tense claims ("I am studying", "I have built") whose key terms do not appear in `resume.json`.

## 5. A hard eligibility requirement is treated like a wish

**What happened.** The Stripe PhD machine learning internship requires being enrolled in a PhD and going back to it afterwards. The system scored it 13 (growth), which is right, but the advice said "Applying anyway costs little" and wrote a full cover letter that frames the missing PhD as something to talk around. For this posting, that wastes the applicant's time.

**Why.** The prompts treat every requirement as soft, because the spec asks the system to counter people who talk themselves out of applying. Nothing separates "3+ years of React" (often flexible) from "currently enrolled in a PhD" (a gate). The same run showed a related extraction problem: three requirement paragraphs (the PhD, practical ML experience, and ML expertise) were merged into one experience requirement worth 2.0 points. It was scored missing as a whole, although the resume has some practical ML project work, and the PhD was counted a second time as the education requirement.

**Fix.** Add an eligibility flag to extracted requirements for enrollment, degree level, work authorization and security clearance. When a gate is not met, the band message should say so first, and the advice should point to a nearby role at the same company (here, Stripe's regular software engineering internship) instead of writing a cover letter. Splitting requirement paragraphs into one item per sentence before scoring would fix the merged requirement.

## 6. Smaller problems

- **The fake posting scored 100% "strong".** Its only scorable requirement was "no experience needed". The red banner comes first and the advice opens with a do-not-send warning, so the user is protected. Still, a score built from one requirement means nothing. The report should say "too few requirements to score" when there are fewer than 3.
- **The pay check compares against the market maximum.** The fake's $48 to $55 an hour came out only 1.13x the market maximum, because Amazon's $100,810 a year converts to $48.47 an hour at 2,080 hours. Against the median midpoint ($26.75) it is about 2x, which is the real warning sign. Tetra Tech's pay could not be compared at all, because its currency was extracted as null and the market data is CAD.
- **The Phase 2 gap agent was cut off in all three Phase 2 runs.** It hit its 4,000-token limit writing notes after its first round of 3 searches and stopped searching. The final Gemini step still produced a valid triage, but with fewer sources than it could have had. In the third run the Gemini step was cut off too (7,982 of 8,000 tokens) and retried at 16,000, which doubled that run's cost to $0.069.
- **Two "quick wins" are really short-term work.** The prompt defines a quick win as a wording change, but the latest triage files "Add a GitHub Actions YAML workflow" (2 hours) and "Add Jest and Supertest tests" (a weekend) under quick wins. Both are new work, not rewording. A code check could move any quick win whose actions start with "Add", "Build" or "Write" to short-term, or the schema could separate the resume edit from the work behind it.
- **Grounded links are not the same as good links.** Every action URL must come from a search result, and that rule held. But the results that came back were third-party certification blogs (planetcert.com, certiguard.io, freecerthub.com), not AWS or Microsoft's own pages. The search could be pointed at official domains with the `site` filter for certification questions.
- **Fixed during the runs:**
  - The research agent once sent the string "null" as a site filter, and Tavily rejected the search with a 400 error. `tools/web_search.py` now treats "null" and "none" as no filter.
  - Phase 2 marked "REST APIs" missing although the resume lists "REST/JSON". The alias is now in `skills.py`, and the Phase 2 re-run shows it as listed.
  - The first gap triage covered only 5 gaps at two levels and gave no advice on eight missing in-demand skills (C#, Azure, Google Cloud, Go, Spark and others). The prompt now requires every absent skill in 25% or more of postings to be covered, and the re-run gave 9 gaps across quick win, short-term and medium-term.

## Overall

What works:
- Anything code can decide, code decides: posting ages, salary maths, skill counts, the fit score from labels, and the verdict rules.
- Every model call uses a strict schema, and both validation and length cut-offs retry once.
- Failures degrade instead of crashing. Unreadable PDFs exit with a message, failed searches become "not completed", and the report is always written.
- On all six Phase 3 runs, the agent used WHOIS and search every time. It caught every planted scam signal in the fake posting.
- Cost was $0.077 for Phase 1 (8 postings, 40 searches), $0.035 for Phase 2, and $0.05 to $0.07 per Phase 3 run.

Where it falls short:
- It is weakest where the model has to interpret wording: either/or requirements, which LinkedIn label wins, and how generous "partial" is.
- The score is stable at the band level, not at the point level.
- The cover letter text needs a human read before it is sent, because it can claim things the resume does not support.
- It cannot tell a hard eligibility requirement from a flexible one, so it can encourage an application that cannot succeed.

My overall take: I would trust it to screen postings and to flag scams. The legitimacy check caught every planted sign in the fake posting, and once the rule was fixed it cleared a real employer. I would not send anything it writes without reading it first. The cover letter advice invented a study habit for me, and the resume edits deserve the same check. I read the fit score as a band, not a precise number.
