# Scoring Check

All runs used `python src/advise.py <pdf> --debug` on 2026-12-09 (Stripe on 2026-12-10) against the Phase 2 `data/resume/resume.json`. Saved runs are in `data/advice/`. The HTML reports are in `reports/runs/`, and the latest Tetra Tech run is `reports/application-report.html`. Any saved run can be re-rendered for free with `python src/advise.py --from-json data/advice/<run>.json`.

How the score works (`src/fit.py`): the posting's requirements get IDs (R = required skill, P = preferred skill, E = experience, D = education). Gemini 3.6 Flash labels each one met, partial or missing at temperature 0, with resume evidence. Code then computes the score: required skills weigh 1.0, preferred 0.5 (capped at 25% of the total), experience 2.0, education 1.0; met earns full weight, partial half. Bands: 75+ strong, 50 to 74 good, 30 to 49 stretch, under 30 growth.

## Summary

| Posting | Expected | Score | Band | Run JSON |
| :-- | :-- | :-- | :-- | :-- |
| Tetra Tech, Full-Stack Developer (Co-op), run 1 | strong or good | 54 | good | `data/advice/full-stack-developer-co-op-tetra-tech-20261209-130753.json` |
| Tetra Tech, Full-Stack Developer (Co-op), run 2 | same | 65 | good | `data/advice/full-stack-developer-co-op-tetra-tech-20261209-131201.json` |
| Tetra Tech, run 3 (after the legitimacy fix) | same | 60 | good | `data/advice/full-stack-developer-co-op-tetra-tech-20261209-133348.json` |
| Cisco, Software Developer Embedded Systems I (Co-op) | weak | 44 | stretch | `data/advice/software-developer-embedded-systems-i-co-op-canada-cisco-20261209-130937.json` |
| Stripe, PhD Machine Learning Engineer, Intern | growth | 13 | growth | `data/advice/phd-machine-learning-engineer-intern-stripe-20261210-215344.json` |

## Tetra Tech, Full-Stack Developer (Co-op): expected strong or good

Why: the role is full-stack web work (React front end, REST APIs, SQL Server, Excel reporting, OpenAI API integration), which overlaps with the resume's React, Node/Express, PostgreSQL/MySQL, REST and Excel. The back end is C# and ASP.NET Core, which the resume does not have, so "good" was the realistic call and "strong" the hopeful one.

Result (run 1): **54, good**. Required skills earned 3.5 of 9: React, REST APIs and Excel met, SQL Server partial (other SQL databases), and C#, ASP.NET Core, OpenAI API, LLMs and VBA missing. Experience ("at least 1 year through coursework, personal projects or work") and education (2nd to 4th year student) were both met.

Recommendation: the band message was "Good fit: apply, and lead with the strengths below." The advice led with React, REST APIs and databases, the earlier senior engineering role, and the Deepfake Detection App. The cover letter framed the C# and ASP.NET Core gap as a move from Node.js/Express and Java/C++ coursework, and the interview prep included a question on exactly that transition.

Did it encourage applying? Yes. One problem: runs 1 and 2 also carried a red legitimacy verdict (a rule bug, see `eval/legitimacy-check.md` and `eval/failure-analysis.md`), so the fit narrative in run 1 opened with a fraud warning. That would have put a real applicant off a real job. After the fix, run 3 came back green, scored 60 (good), and its advice opens with "Good fit: apply, and lead with the strengths below" with no warning.

I agree with "good", and I would apply. It matches my own read before running it. The front-end, REST and reporting parts fit, and the gap is the Microsoft back end (C#, ASP.NET Core, SQL Server, VBA). That gap is real but learnable from Java and C++, which is how the cover letter framed it.

## Cisco, Software Developer Embedded Systems I (Co-op): expected weak

Why: the role is embedded C/C++ on networking hardware (memory management, concurrency, TCP/IP, Ethernet, routing and switching, plus a long preferred list: embedded Linux, device drivers, BGP/OSPF, JTAG, FPGA). The resume has C and C++ from coursework and Linux, but nothing on networking or embedded work.

Result: **44, stretch**. Of 13 required skills, 5 were met (C, C++, operating systems, Linux, Git) and 2 partial (data structures, algorithms); memory management, concurrency, TCP/IP, Ethernet, routing and switching were missing. Of 21 preferred skills, 5 were met (Python, test automation, CI/CD, GitHub Actions, Agile). The 25% cap kept the long preferred list from dragging the score lower. Experience was partial and education met.

Recommendation: "Stretch: worth applying if the role excites you." The advice led with the C/C++ and Linux coursework, the engineering degree and the SCADA integration work. One line went too far: the cover letter's gap framing says "I am actively broadening my networking foundation by studying socket programming and TCP/IP protocol architectures", which nothing on the resume supports (see `eval/failure-analysis.md`).

Did it encourage applying? Yes, without overselling it. Nothing in the report told the candidate not to apply, which is what the design asks for (the advice prompt forbids it unless the posting is fraudulent).

The score is higher than the "weak" expectation. "Operating systems: met" is generous, since the resume lists Linux and macOS as platforms but no OS course or kernel work.

I think 44, stretch, is fair, and the encouragement was right. The C/C++ and Linux basics are there and the networking and embedded depth is not. The report said "worth applying if the role excites you" without pretending the gap is small.

## Stripe, PhD Machine Learning Engineer, Intern: expected growth

Why: I added this run so the check covers the bottom band as well. The role is a PhD machine learning internship (fraud detection, foundation models, the Stripe Assistant), and its minimum requirements include being enrolled in a PhD in computer science or machine learning and returning to it after the internship. The resume has Python, a YOLO integration and a deepfake detection project, but no PhD and none of the named libraries (Pandas, NumPy, scikit-learn, Spark).

Result: **13, growth**, 2.0 of 15.0 points. Of 10 required skills, Python was met and machine learning partial (the YOLO dashboard and the Deepfake Detection App); Scala, Spark, Pandas, NumPy, scikit-learn, supervised and unsupervised learning, and MLOps were missing. Of the preferred skills, test coverage and pull requests were partial, and LLMs and reinforcement learning missing. Experience (weight 2.0) and the PhD education requirement were both missing.

Recommendation: "Growth target: a real gap today, with a concrete path to close it. Applying anyway costs little." The fit summary did say the candidate "is much better aligned with full-stack or frontend software engineering intern roles", but the advice still wrote a full cover letter that frames the missing PhD as something to talk around.

Legitimacy came back green with high confidence (stripe.com registered 1995, the posting found on stripe.com). The pay, CA$133,100 to CA$162,300 a year, was flagged as a minor red because it is far above the co-op market from Phase 1. The agent noted that it matches PhD machine learning roles at large tech companies, and the verdict stayed green.

Did it encourage applying? Too much. I agree with 13 and the growth band, and I would not apply to this posting. Enrollment in a PhD is an eligibility gate, not an ideal-candidate wish, so "applying anyway costs little" is the wrong advice here. The report should say that plainly and point me to Stripe's regular software engineering internships instead (see `eval/failure-analysis.md`).

## Consistency check: Tetra Tech run twice

| | Run 1 | Run 2 |
| :-- | :-- | :-- |
| Score | 54 | 65 |
| Band and recommendation | good, "apply and lead with strengths" | good, "apply and lead with strengths" |
| Requirements scored | 12 | 13 |
| Legitimacy verdict | red (rule bug) | red (rule bug) |
| Cost | $0.069 | $0.072 |

A third run after the legitimacy fix scored **60, good**, so the three runs were 54, 65 and 60.

The band and the recommendation were the same, but the score moved 11 points. Comparing the rows by requirement text shows two causes:

1. **The requirement list changed**, because Phase 3 extracts the posting again on every run. In run 1, OpenAI API was a required skill and VBA was listed; in run 2, OpenAI API moved to preferred, VBA became "Visual Basic", and "state management" appeared as a new required skill. Two later extraction-only runs on the same PDF also disagreed on whether Visual Basic is required.
2. **Partial versus missing is a judgment call.** C# and ASP.NET Core were "missing" in run 1 and "partial" in run 2 (credit for Java and C++ as transferable). Machine Learning went from partial to met.

Neither run invented evidence: every "met" pointed at a real resume line (Excel, React, REST). The variation is in how generous the labels are and in which requirements exist, not in made-up skills.

Is this acceptable? For deciding whether to apply, yes, because both runs said "good, apply". As a number to compare postings, no: an 11-point swing is larger than the gap between many postings. The fix I would make next is to reuse the extracted posting when the PDF hash is unchanged (Phase 1 already does this for `data/jobs/`), so repeated runs score the same requirement list and only the labels can vary.

My read: this is good enough to decide whether to apply, but not to rank postings by score. All three runs gave the same band and the same advice, and the reports were equally useful as application advice: the wording changed, the substance did not. But with an 11-point spread on one posting, two postings 5 points apart cannot be put in order with any confidence.
