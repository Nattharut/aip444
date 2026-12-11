"""Company research: a tool-using agent that searches the web about a posting's employer (Phases 1 and 3)."""
from datetime import datetime
from urllib.parse import urlparse

import config
from llm import load_prompt, run_agent
from runtime import AppError
from schemas import CompanyResearch, ResearchRecord

FINAL_INSTRUCTION = (
    "The investigation is over. Write the CompanyResearch JSON using only the search results above. "
    "Every URL must be one that appears in the results; use null where the results say nothing."
)


def _domain(url):
    return urlparse(url if "://" in url else "https://" + url).netloc.lower().removeprefix("www.")


def ground_urls(result, seen_urls, log, tag):
    """Drop URLs the model did not get from a search, so the report never links to an invented page."""
    seen = {u.rstrip("/") for u in seen_urls}
    seen_domains = {_domain(u) for u in seen_urls}
    dropped = [u for u in result.sources if u.rstrip("/") not in seen]
    result.sources = [u for u in result.sources if u.rstrip("/") in seen]
    for item in result.recent_news:
        if item.url and item.url.rstrip("/") not in seen:
            dropped.append(item.url)
            item.url = None
    for signal in result.culture_signals:
        if signal.source_url and signal.source_url.rstrip("/") not in seen:
            dropped.append(signal.source_url)
            signal.source_url = None
    # The website only needs its domain to have come up in a search result.
    if result.website and _domain(result.website) not in seen_domains:
        dropped.append(result.website)
        result.website = None
    if dropped:
        log.log(tag, f"Dropped {len(dropped)} URL(s) not returned by any search: {', '.join(dropped[:5])}")


def research_company(ctx, record):
    """Research the posting's company. Never raises: a failure is recorded so the posting can still be saved."""
    posting = record.posting
    tag = f"research:{record.slug[:24]}"
    now = datetime.now()
    if not posting.company:
        ctx.log.log(tag, "No company name in the posting; research skipped")
        return ResearchRecord(status="skipped", error="the posting does not name a company", researched_at=now)

    user = "\n".join([
        "<posting>",
        f"Title: {posting.title}",
        f"Company: {posting.company}",
        f"Location: {posting.location or 'not listed'} ({posting.remote_status})",
        f"URLs in the posting: {', '.join(record.source.urls[:8]) or 'none'}",
        f"Contact emails in the posting: {', '.join(record.source.emails[:5]) or 'none'}",
        f"Responsibilities: {'; '.join(posting.responsibilities[:6])}",
        "</posting>",
    ])
    ctx.log.status(f"Researching {posting.company}...")
    try:
        result, trace = run_agent(
            ctx, tag, config.AGENT_MODEL, load_prompt("research_company", TODAY=ctx.today.isoformat()), user,
            tools=["web_search"], schema=CompanyResearch, max_rounds=config.RESEARCH_MAX_ROUNDS,
            max_tool_calls=config.RESEARCH_MAX_TOOL_CALLS, final_instruction=FINAL_INSTRUCTION,
            final_reasoning=config.AGENT_REASONING, final_max_tokens=config.EXTRACT_MAX_TOKENS,
        )
    except AppError as err:
        ctx.log.warn(f"Research on {posting.company} failed: {err}")
        return ResearchRecord(status="failed", error=str(err), researched_at=now, model=config.AGENT_MODEL)

    queries = [c["arguments"].get("query", "") for c in trace.tool_calls if c["name"] == "web_search"]
    if not ctx.mock and not any(c["summary"][0].isdigit() or c["summary"] == "cached" for c in trace.tool_calls):
        # Every search failed, so whatever the model wrote came from memory.
        ctx.log.warn(f"Research on {posting.company}: no search succeeded; not keeping an answer written from memory")
        return ResearchRecord(status="failed", error="no web search succeeded", researched_at=now,
                              model=config.AGENT_MODEL, queries=queries)
    if not ctx.mock:
        ground_urls(result, trace.seen_urls, ctx.log, tag)
    ctx.log.log(tag, f"Research done: {len(queries)} search(es), {len(result.recent_news)} news item(s), "
                     f"{len(result.culture_signals)} culture signal(s), confidence {result.confidence}")
    return ResearchRecord(status="ok", researched_at=now, model=config.AGENT_MODEL, queries=queries, result=result)
