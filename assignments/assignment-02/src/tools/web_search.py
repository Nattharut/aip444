"""Tavily web search for the agents: one call, formatted results, errors as text."""
import os
import sys
from urllib.parse import urlparse

import config
import mock
import runtime

_client = None
# Per-process: the agents repeat queries across postings and rounds, and each
# real call spends a Tavily credit.
_cache = {}


def _get_client():
    global _client
    if _client is None:
        from tavily import TavilyClient
        _client = TavilyClient(api_key=os.environ["TAVILY_API_KEY"])
    return _client


def _format(ctx, query, site, results):
    head = f'Search results for "{query}"'
    if site:
        head += f" [site:{site}]"
    lines = [f"{head} (searched {ctx.today.isoformat()}):"]
    for i, r in enumerate(results, 1):
        excerpt = (r.get("content") or "").strip()
        if len(excerpt) > config.SEARCH_EXCERPT_CHARS:
            excerpt = excerpt[:config.SEARCH_EXCERPT_CHARS].rstrip() + "..."
        lines.append("")
        lines.append(f"[{i}] {r.get('title') or '(untitled)'}")
        lines.append(f"URL: {r['url']}")
        if r.get("published_date"):
            lines.append(f"Published: {r['published_date']}")
        lines.append(f"Excerpt: {excerpt}")
    return "\n".join(lines)


def search(ctx, query, site=None):
    """Returns (text for the model, short summary)."""
    # DeepSeek sometimes sends the string "null" instead of JSON null, and
    # Tavily rejects include_domains=["null"] with a 400.
    if isinstance(site, str) and site.strip().lower() in ("", "null", "none"):
        site = None
    if ctx.mock:
        return mock.canned_search(query), "mock: canned results"

    key = (" ".join(query.lower().split()), (site or "").strip().lower() or None)
    if key in _cache:
        return _cache[key], "cached"

    if not os.environ.get("TAVILY_API_KEY"):
        return ("Error: web search is unavailable (TAVILY_API_KEY is not set). "
                "Continue with what you have and list this check as not completed."), "failed: no key"

    site = (site or "").strip() or None
    try:
        ctx.counters.searches += 1
        response = _get_client().search(
            query=query, search_depth="basic", max_results=config.SEARCH_RESULTS,
            include_domains=[site] if site else None)
    except Exception as err:
        # Covers a used-up quota, a bad key, rate limits and network errors.
        detail = " ".join(f"{type(err).__name__}: {err}".split())[:400]
        return (runtime.redact(f"Error: the search failed ({detail}). "
                               "Continue with what you have and list this check as not completed."),
                f"failed: {type(err).__name__}")

    results = response.get("results", [])
    if not results:
        text = (f'No results for "{query}". Try different words, or record that you found no evidence.')
        return text, "0 results"
    text = _format(ctx, query, site, results)
    domains = ", ".join(urlparse(r["url"]).netloc.removeprefix("www.") for r in results[:3])
    _cache[key] = text
    return text, f"{len(results)} results ({domains})"


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit('usage: python -m tools.web_search "query" [site]')
    runtime.load_env()
    ctx = runtime.Ctx(log=runtime.Logger(debug=True), budget=None, client=None, mock=False,
                      paths=config.output_paths(mock=True), today=config.today())
    text, summary = search(ctx, sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
    print(text)
    print(f"\nsummary: {summary}")
