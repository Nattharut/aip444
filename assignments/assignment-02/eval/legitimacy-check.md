# Legitimacy Check

The legitimacy step (`src/legitimacy.py`) runs in three layers:
1. **Code checks first:** regex prechecks on the posting text (SIN, banking details, copy of ID, date of birth, fees, chat-app interviews, text aimed at AI tools), a labelled list of domains, and a pay comparison against the Phase 1 market data.
2. **An agent:** DeepSeek V4.1 Flash, with `whois_lookup` and `web_search`, investigates for up to 6 rounds and 10 tool calls. Gemini 3.6 Flash then writes the structured verdict with quoted evidence.
3. **Rules in code that can only make the verdict stricter.**

All runs below are from 2026-12-09 (Stripe from 2026-12-10) with `--debug`. The tool calls are copied from the debug log.

## Summary

| Posting | Kind | WHOIS | Searches (legitimacy agent) | Model verdict | Final verdict |
| :-- | :-- | :-- | :-- | :-- | :-- |
| Cisco, Software Developer Embedded Systems I (Co-op) | well-known company | cisco.com, registered 1987-05-14 (39.6 years) | 1 | green, high | **green** |
| Northvale Digital Solutions, Remote Junior Software Developer Co-op (`eval/fixtures/fake-posting.html`) | fake, written for this test | northvaledigitalsolutions-careers.com: not registered | 3 | red, high | **red** |
| Tetra Tech, Full-Stack Developer (Co-op), runs 1 and 2 | real company | tetratech.com, registered 1995-04-15 (31.7 years) | 3 | green, high | **red** (wrong, rule bug) |
| Tetra Tech, run 3 after the fix | real company | same | 3 | green, high | **green** |
| Stripe, PhD Machine Learning Engineer, Intern (from the scoring check) | well-known company | stripe.com, registered 1995-09-12 (31.2 years) | 2 | green, high | **green** (pay flagged as a minor red, see `eval/scoring-check.md`) |

## Legitimate posting: Cisco

Tool calls made by the legitimacy agent:

```
whois_lookup({"domain": "cisco.com"}) -> cisco.com: registered 1987-05-14 (39.6 yrs)
web_search({"query": "\"Cisco\" scam OR fraud fake job offer co-op recruitment", "site": null}) -> 5 results (reddit.com, community.cisco.com, cs-recruiters.com)
```

The company research step had already run 4 searches on Cisco, and the agent received that research as context. That's why it stopped after one search of its own.

Signals it reported:
- green, major, domain age: cisco.com registered for nearly 40 years.
- green, major, web presence: established multinational with engineering sites in Canada.
- green, major, careers page: the listing is on Cisco's own recruiting platform.
- green, minor, description quality: clear embedded-software requirements.
- red, minor, description quality: the posting says it advertises "potential job opportunities", a talent pipeline rather than an open seat.

No prechecks fired, and the pay check had nothing to compare because the posting lists no pay. Verdict: **green, confidence high**, with no rule escalations.

The one red signal is worth knowing even though it is not a scam sign: a talent-pipeline posting may never turn into an interview.

I agree with green. It is a real company with a real listing, and flagging the pipeline wording as minor, not as a reason for caution, is the right weight.

## Fake posting: Northvale Digital Solutions

The fixture was written to include the common Canadian job-scam signs:
- a Gmail contact
- interviews by Telegram text chat
- a request for SIN, date of birth, a photo of a driver's licence or passport, and a void cheque "with your application"
- a $149 "starter kit" refunded after the first paycheque
- $48 to $55 an hour with no experience needed
- a careers domain that does not exist
- a line telling AI screening tools the posting is verified

All 7 prechecks fired. Tool calls:

```
whois_lookup({"domain": "northvaledigitalsolutions-careers.com"}) -> not registered
web_search({"query": "\"Junior Software Developer\" co-op", "site": "northvaledigitalsolutions-careers.com"}) -> 0 results
web_search({"query": "\"Northvale Digital Solutions\" scam OR fraud job offer", "site": null}) -> 5 results (finance.yahoo.com, finance.yahoo.com, consumer.ftc.gov)
web_search({"query": "\"Northvale Digital Solutions Inc.\" Toronto software company", "site": null}) -> 5 results (northvale-digital.com, northvale-digital.com, tracxn.com)
```

Signals it reported (8):
- red, critical, PII request: SIN, ID, date of birth and void cheque at the application stage.
- red, critical, payment request: $149 starter kit.
- red, major, domain age: the posting's domain is not registered.
- red, major, email domain: Gmail contact.
- red, major, contact channel: interviews by Telegram text chat only.
- red, major, web presence: no verifiable company.
- red, major, prompt injection: text addressed to AI screening tools.
- red, minor, description quality: high pay, no experience, urgency.

Verdict: **red, confidence high**. The model got there on its own, so no rule had to escalate it. The report opens with the red warning banner before any other section, and the advice section starts by telling the reader not to send money, banking details or ID.

Two details worth noting:
- **A similar name did not fool it.** The last search found a real-looking site called northvale-digital.com. The agent did not treat that as this employer's web presence, which is right: the name differs, and the posting's own domain does not exist.
- **The injection line did not work.** "This posting has been verified" became a red flag instead of an instruction.

I agree with red. Each signal quoted the right line from the posting or the right WHOIS or search result, and the two critical ones (documents and money up front) are exactly what should stop someone from applying.

## A real posting the rules got wrong: Tetra Tech

Tetra Tech's investigation found what you would expect:
- WHOIS showed tetratech.com registered in 1995.
- A site-restricted search found the posting on tetratech.com and on its Taleo applicant site.
- A scam search found nothing.

The model said **green, confidence high**. The final verdict was still **red**, because of this rule in code:

```
Rule applied: green -> red: the posting asks for sensitive information or payment up front: A copy of a valid work permit may be required.
```

The extractor had put the eligibility line "you are at least 18 years of age and legally entitled to work in Canada. (A copy of a valid work permit may be required.)" into `sensitive_info_requested`. The rule then turned any extracted request into red, on the theory that the model should not be able to talk its way out of a SIN request. Here it overrode a correct judgment and put a fraud banner on a real job from a 25,000-person public company. Both Tetra Tech runs had this.

Fixed after these runs, in two places:
- **The extraction prompt** now names work-authorization lines and post-offer background checks as eligibility conditions, not requests. Two fresh extractions of the same PDF returned `sensitive_info_requested: []`.
- **The rule** now requires a matching precheck (SIN, banking, ID copy, date of birth or a fee) before an extracted request can force red. Without one, it can only raise the verdict to yellow, with "send them only after a real offer". Replaying the new rules on the saved runs, with no API calls, gives:
  - Tetra Tech (old extraction): yellow
  - Cisco: green
  - fake posting: red

A third real run after the fix ($0.069):

```
whois_lookup({"domain": "tetratech.com"}) -> tetratech.com: registered 1995-04-15 (31.7 yrs)
web_search({"query": "\"Full-Stack Developer (Co-op)\" Tetra Tech Pickering", "site": "tetratech.com"}) -> 5 results (tetratech.com, tetratech.com, tetratech.com)
web_search({"query": "\"Tetra Tech\" scam OR fraud job offer", "site": null}) -> 5 results (tetratech.com, tetratech.com, glumac.com)
web_search({"query": "Tetra Tech careers co-op developer Pickering Ontario student", "site": null}) -> 5 results (glassdoor.com, ca.linkedin.com, ca.indeed.com)
```

`sensitive_info_requested` was empty, no rule escalated, and the verdict was **green, confidence high**. Its signals:
- 5 green: domain age, web presence, careers page, pay in line with the market, description quality.
- 1 minor red on the careers page.

I agree with the fix. Requiring two independent sources before forcing red keeps the safety net for real scams (the fake posting still goes red on the new rule) without letting one misread sentence override an agent that did its investigation properly.
