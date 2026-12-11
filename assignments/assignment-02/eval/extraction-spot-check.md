# Extraction Spot-Check

Claude Code drafted the Expected column from the text of each PDF on 2026-12-09, before `analyze_market.py` had extracted either posting. I then checked those values against both PDFs myself, and they stand as written. The Extracted column comes from `data/jobs/<slug>.json` after the first Phase 1 run.

The two postings were picked because they differ in the ways that trip up extraction: BDO gives an annual salary range for a co-op, lists no hard requirements (only technologies in the duties), and the posting says Ottawa although LinkedIn search lists it under Toronto. Nexus Energy gives an hourly wage twice (card and body), a "1 month ago" relative date, and is closed ("No longer accepting applications").

### Posting: Co-op or Intern, Full-Stack Developer (January 2027), BDO Canada

Source: `input/jobs/bdo-full-stack-developer-coop.pdf` (LinkedIn 4492787125)

| Field | Expected | Extracted | Correct? |
| :-- | :-- | :-- | :-- |
| Job title | Co-op or Intern, Full-Stack Developer (January 2027) | Co-op or Intern, Full-Stack Developer (January 2027) | ✅ |
| Company | BDO Canada | BDO Canada | ✅ |
| Location | Ottawa, ON | Ottawa, ON | ✅ |
| Remote status | hybrid | hybrid | ✅ |
| Term | January 2027 start, length not stated | January 2027 (employment type internship_coop, not LinkedIn's "Full-time" tag) | ✅ |
| Posting date evidence | "Reposted 1 week ago" | "Reposted 1 week ago" | ✅ |
| posting_age_days | 7 (captured the same day it was extracted) | 7 (posted 2026-12-02) | ✅ |
| Required skills | None stated as requirements. The duties name ASP.NET Core, C#, React or Angular, JavaScript and Azure, so those are the reasonable "required" list | ASP.NET Core, C#, React, Angular, JavaScript, Azure, Python | ⚠️ "React or Angular" became both; Python is only GenAI "exposure" |
| Preferred skills | Microsoft stack experience ("not required but is considered an asset") | Microsoft stack | ✅ |
| Experience | None required, student role, no years given | experience_years_min null, seniority intern_coop | ✅ |
| Education | Candidate for Math, Computer Science, Engineering, or related field | Candidate for Math, Computer Science, Engineering, or related field | ✅ |
| Salary | $51,000 to $78,000 per year (currency not written, CAD implied) | 51,000 to 78,000, year, currency null (left blank because the posting does not say CAD) | ✅ |
| Key responsibilities | Full-stack work in ASP.NET Core and React/Angular; build on Azure; GenAI innovation program (Azure OpenAI, Python); solve client problems | Those 4, plus 2 lines from the "how we define success" list | ✅ (2 extra) |
| Sensitive info requested | None | [] | ✅ |

### Posting: Junior Developer - Winter 2027 Co-op, Nexus Energy Inc.

Source: `input/jobs/nexus-energy-junior-developer-coop.pdf` (LinkedIn 4463495384)

| Field | Expected | Extracted | Correct? |
| :-- | :-- | :-- | :-- |
| Job title | Junior Developer - Winter 2027 Co-op | Junior Developer - Winter 2027 Co-op | ✅ |
| Company | Nexus Energy Inc. | Nexus Energy Inc. | ✅ |
| Location | Toronto, ON | Toronto, ON, Canada | ✅ (added "Canada") |
| Remote status | onsite | onsite | ✅ |
| Term | Co-op, Winter Term (Winter 2027), length not stated | Winter 2027, but employment type full_time | ⚠️ took LinkedIn's "Full-time" tag over "Job Type & Duration: Co-op" |
| Posting date evidence | "Reposted 1 month ago" | "Reposted 1 month ago" | ✅ |
| posting_age_days | About 30 ("1 month" is approximate) | 30 (posted 2026-11-09) | ✅ |
| Required skills | One of Python, Go, TypeScript or JavaScript; object-oriented programming; SQL and relational databases; Git | Python, Go, TypeScript, JavaScript, Object-oriented programming, SQL, Relational databases, Git | ⚠️ "one or more of" became all four languages |
| Preferred skills | Web development, APIs, database technologies; personal or open-source projects; interest in AI and automation | Web development, REST APIs | ⚠️ "APIs" became "REST APIs"; projects and AI interest dropped (database technologies dropped on purpose, see its note) |
| Experience | None required ("entry-level student placement"), no years given | experience_years_min null, seniority intern_coop; experience_text repeats the enrolment sentence | ✅ |
| Education | Currently enrolled in a post-secondary program in CS, Software Eng., Computer Eng., IT, Data Science, AI/ML or related | Same sentence, verbatim | ✅ |
| Salary | $20.00 to $22.00 per hour, CAD | 20 to 22, CAD, hour (quoted from the LinkedIn header) | ✅ |
| Key responsibilities | Build, test and maintain internal apps; database, data integration and automation work; web apps, APIs and reporting tools; fix defects; documentation; code reviews; research AI tools and support AI proofs of concept | All 9 duty lines, close to verbatim | ✅ |
| Sensitive info requested | None ("Authorized to work in Canada" is an eligibility question, not a request for documents) | [] | ✅ |

## Summary

Out of 28 field checks, 24 matched and 4 were partly wrong. None were invented outright.

The extractor got the fields with one clear answer right every time: title, company, location, remote status, education, salary and the date. Both ages were correct (7 and 30 days) because the model only reads the relative phrase and the code does the date arithmetic from the PDF's capture date. Salary was handled carefully. BDO's range stayed annual with the currency left null because the posting never writes "CAD", and Nexus's hourly range kept its CAD and period. Neither posting was flagged for sensitive information, and both employer "AI disclosure" paragraphs were recognised as boilerplate, not instructions.

The misses share one cause: the model flattens "either/or" wording. "React or Angular" and "one or more programming languages such as Python, Go, TypeScript, or JavaScript" both came out as lists where every item is required, and BDO's "exposure to GenAI (Azure OpenAI - python)" turned Python into a requirement. This matters beyond these two files, because the market statistics count required skills per posting, so Go and TypeScript each get one extra "required" vote from Nexus. The other miss is employment type. For BDO the model ignored LinkedIn's "Full-time" header tag and chose co-op; for Nexus it took the same tag and chose full-time, even though the body says "Job Type & Duration: Co-op". The extraction is not consistent about which part of a LinkedIn page wins.

I agree with all of these calls. The ⚠️ marks are the right level: each of those fields held the right information, just over-expanded or mislabelled. That is a different failure from a missed or invented value, and none of those happened.
