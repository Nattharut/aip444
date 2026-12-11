"""WHOIS lookup for the legitimacy agent: domain age, registrar and registrant, with refusals for hosts that prove nothing."""
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import date, datetime, timezone
from urllib.parse import urlparse

import tldextract
import whois
from whois.exceptions import PywhoisError

import config
import mock
import runtime

LOOKUP_TIMEOUT_SECONDS = 20

# A job board's or ATS vendor's WHOIS describes the vendor, so looking it up
# tells the agent nothing about the employer.
JOB_BOARDS = {
    "linkedin.com", "indeed.com", "glassdoor.com", "glassdoor.ca", "workopolis.com", "ziprecruiter.com",
    "monster.com", "monster.ca", "simplyhired.com", "jobbank.gc.ca", "talent.com", "greenhouse.io", "lever.co",
    "myworkdayjobs.com", "myworkdaysite.com", "workday.com", "ashbyhq.com", "smartrecruiters.com", "icims.com",
    "taleo.net", "successfactors.com", "jobvite.com", "bamboohr.com", "breezy.hr", "recruitee.com", "workable.com",
    "applytojob.com", "dayforcehcm.com", "ultipro.com", "adp.com", "eightfold.ai", "oraclecloud.com",
    "paylocity.com", "rippling.com",
}
FREE_MAIL = {
    "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "yahoo.com", "yahoo.ca", "icloud.com",
    "me.com", "aol.com", "proton.me", "protonmail.com", "gmx.com", "mail.com", "zoho.com", "yandex.com",
}

PRIVACY = re.compile(
    r"privacy|redact|proxy|withheld|data protected|not disclosed|contact privacy|whoisguard|domains by proxy|identity protection",
    re.IGNORECASE)
HOSTNAME = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}$")

# No network: the public-suffix list bundled with tldextract is enough.
_extract = tldextract.TLDExtract(suffix_list_urls=())
_cache = {}


def _normalize(raw):
    """Reduce an email, URL or hostname to a bare lowercase ASCII hostname, or None."""
    text = raw.strip().lower()
    if "@" in text:
        text = text.rsplit("@", 1)[1]
    if "://" in text:
        text = urlparse(text).netloc
    text = text.split("/")[0].split("?")[0].split("#")[0]
    text = text.rsplit("@", 1)[-1].split(":")[0].rstrip(".").removeprefix("www.")
    try:
        text = text.encode("idna").decode("ascii")
    except UnicodeError:
        return None
    return text if HOSTNAME.match(text) else None


def _first(value):
    if isinstance(value, (list, tuple, set)):
        value = next((v for v in value if v), None)
    return str(value).strip() if value else None


def _dates(value):
    """Datetimes from a field that may be None, a str, a datetime or a list of them, as naive UTC dates."""
    out = []
    for v in value if isinstance(value, (list, tuple, set)) else [value]:
        if isinstance(v, str):
            try:
                v = datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
            except ValueError:
                continue
        if isinstance(v, datetime):
            if v.tzinfo:
                v = v.astimezone(timezone.utc)
            out.append(v.date())
        elif isinstance(v, date):
            out.append(v)
    return out


def _registrant(record):
    for field in ("org", "registrant_organization", "registrant_org", "registrant", "registrant_name", "name"):
        value = _first(record.get(field))
        if value:
            return None if PRIVACY.search(value) else value
    return None


def _query(domain):
    # quiet and timeout are python-whois options: the first stops it printing to
    # stdout, the second bounds each socket read (the thread timeout bounds the whole lookup).
    return whois.whois(domain, quiet=True, timeout=10)


def registered_domain(raw):
    """acme.com for "jobs@careers.acme.com", "https://www.acme.com/x" or "acme.com"; None if it isn't a domain."""
    d = _normalize(raw)
    return (_extract(d).top_domain_under_public_suffix or d) if d else None


def lookup(ctx, domain):
    """Returns (text for the model, short summary)."""
    d = registered_domain(domain)
    if d is None:
        return f"Error: {domain!r} is not a domain name. Pass something like acme.com.", "bad domain"

    if d in JOB_BOARDS:
        return (f"{d} is a job board or applicant-tracking system. Its WHOIS record describes that vendor and says "
                "nothing about the employer. Look up the employer's own domain instead."), "refused: job board/ATS"
    if d in FREE_MAIL:
        return (f"{d} is a free email provider. A hiring contact on a free address instead of the company's own "
                "domain is a red flag for a real employer. Its WHOIS says nothing about the employer."), "free email provider"
    if ctx.mock:
        return mock.canned_whois(d), "mock"
    if d in _cache:
        return _cache[d]

    ctx.counters.whois_lookups += 1
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        record = pool.submit(_query, d).result(timeout=LOOKUP_TIMEOUT_SECONDS)
    except PywhoisError as err:
        # "No match" and "NOT FOUND" mean unregistered; any other whois-library failure is a lookup failure.
        if re.search(r"no match|not found|no entries|no data found|available", str(err), re.IGNORECASE) \
                or type(err).__name__ == "WhoisDomainNotFoundError":
            return _remember(d, _not_registered(d))
        return _failed(d, f"{type(err).__name__}: {err}", "WhoisError")
    except FutureTimeout:
        return _failed(d, f"timed out after {LOOKUP_TIMEOUT_SECONDS} s", "timeout")
    except Exception as err:
        return _failed(d, f"{type(err).__name__}: {err}", type(err).__name__)
    finally:
        # wait=False so a hung socket cannot hold the agent past the timeout.
        pool.shutdown(wait=False)

    created = _dates(record.get("creation_date"))
    if not record.get("domain_name") and not created:
        return _remember(d, _not_registered(d))
    return _remember(d, _describe(ctx, d, record, created))


def _remember(d, result):
    _cache[d] = result
    return result


def _not_registered(d):
    return (f"{d} is not registered: WHOIS has no record. An employer website or email on an unregistered "
            "domain is a major red flag."), "not registered"


def _failed(d, reason, short):
    reason = " ".join(runtime.redact(reason).split())[:200]
    return (f"Error: WHOIS lookup for {d} failed ({reason}). Record this check as not completed; "
            "it is not evidence either way."), f"failed: {short}"


def _describe(ctx, d, record, created):
    expires = _dates(record.get("expiration_date") or record.get("registry_expiry_date"))
    registrar = _first(record.get("registrar")) or "not listed"
    org = _registrant(record)
    country = _first(record.get("country") or record.get("registrant_country"))

    parts = []
    summary = f"{d}: registration date not listed"
    if created:
        born = min(created)
        days = (ctx.today - born).days
        years = days / 365.25
        parts.append(f"registered {born.isoformat()} ({years:.1f} years ago, {days} days)")
        summary = f"{d}: registered {born.isoformat()} ({years:.1f} yrs)"
    else:
        parts.append("registration date not listed")
    parts.append(f"expires {max(expires).isoformat()}" if expires else "expiry not listed")
    parts.append(f"registrar {registrar}")
    parts.append("organization: " + (org or "not shown (redacted by a privacy service or not published; "
                                            "common, not a red flag on its own)"))
    parts.append(f"country: {country or 'not listed'}")
    text = f"{d}: " + ", ".join(parts)
    if created and days < 365:
        text += ". Registered less than 1 year ago."
    return text, summary


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python -m tools.whois_lookup <domain> [...]")
    runtime.load_env()
    ctx = runtime.Ctx(log=runtime.Logger(debug=True), budget=None, client=None, mock=False,
                      paths=config.output_paths(mock=True), today=config.today())
    for arg in sys.argv[1:]:
        text, summary = lookup(ctx, arg)
        print(f"> {arg}\n{text}\n  summary: {summary}\n")
