"""Tools the agents can call: Tavily web search and WHOIS lookup."""
from tools import web_search, whois_lookup

TOOL_SPECS = {
    "web_search": {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": (
                "Search the web with Tavily. Returns up to 5 results, each with title, URL, published date when "
                "known, and an excerpt. Use specific queries: put the company name in quotes and add the city or "
                "industry to avoid companies with similar names. Use `site` to search one website only, for "
                "example the company's own domain to check whether a job is on its careers page."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "The search query, e.g. '\"Acme Robotics\" Toronto layoffs 2026'"},
                    "site": {"type": ["string", "null"],
                             "description": "Optional domain to restrict results to, e.g. 'acme.com'. null for the whole web."},
                },
                "required": ["query", "site"],
                "additionalProperties": False,
            },
        },
    },
    "whois_lookup": {
        "type": "function",
        "function": {
            "name": "whois_lookup",
            "description": (
                "Look up a domain's WHOIS registration: creation date (and age), expiry date, registrar, "
                "registrant organization and country when not redacted. Pass a bare domain such as 'acme.com' "
                "(a URL or email address is reduced to its domain). Job boards and applicant-tracking systems "
                "(LinkedIn, Indeed, Workday, Greenhouse...) are refused because their registration says nothing "
                "about the employer."
            ),
            "parameters": {
                "type": "object",
                "properties": {"domain": {"type": "string", "description": "Domain to look up, e.g. 'acme.com'"}},
                "required": ["domain"],
                "additionalProperties": False,
            },
        },
    },
}

HANDLERS = {"web_search": web_search.search, "whois_lookup": whois_lookup.lookup}


def run_tool(ctx, name, args):
    """Run one tool call. Returns (text for the model, short summary for the debug log).

    Errors go back to the model as text naming what was wrong, so it can fix
    the call instead of the run crashing.
    """
    if name not in HANDLERS:
        return f"Error: unknown tool {name!r}. Available tools: {', '.join(HANDLERS)}.", "unknown tool"
    allowed = set(TOOL_SPECS[name]["function"]["parameters"]["properties"])
    unknown = set(args) - allowed
    if unknown:
        return (f"Error: unknown argument(s) {', '.join(sorted(unknown))} for {name}. "
                f"Valid arguments: {', '.join(sorted(allowed))}."), "bad arguments"
    required = TOOL_SPECS[name]["function"]["parameters"]["required"]
    if name == "web_search":
        required = ["query"]  # site is nullable; some models leave it out
    missing = [a for a in required if not args.get(a)]
    if missing:
        return f"Error: missing argument(s) {', '.join(missing)} for {name}.", "bad arguments"
    return HANDLERS[name](ctx, **args)
