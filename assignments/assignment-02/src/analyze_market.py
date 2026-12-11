#!/usr/bin/env python3
"""Phase 1: extract every job posting PDF, research each company, and write the market analysis.

Usage:
    python src/analyze_market.py               # process input/jobs/*.pdf
    python src/analyze_market.py --debug       # log every extraction, tool call and LLM call to stderr
    python src/analyze_market.py --dry-run     # show what would be processed, without API calls
"""
import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import config
import llm
import runtime
from documents import sha256_file
from extract import extract_posting
from llm import load_prompt, structured_call
from market import compact_summaries, compute_stats, fingerprint, render_market_md
from research import research_company
from runtime import AppError, BudgetExceeded, fail, write_json, write_text
from schemas import JobRecord, MarketAnalysis, MarketInsights, PostingRef
from skills import skill_key

MIN_POSTINGS = 8
# Research on a company is reused for another posting from the same company if
# it is this recent, so a second BMO posting doesn't spend another 3 searches.
RESEARCH_REUSE_DAYS = 30


def load_records(jobs_dir, log):
    """Every saved posting, keyed by the SHA-256 of its PDF. The JSON files are the manifest."""
    records = {}
    for path in sorted(Path(jobs_dir).glob("*.json")):
        try:
            record = JobRecord.model_validate_json(path.read_text(encoding="utf-8"))
        except (ValueError, OSError) as err:
            # Treated as absent: the PDF it came from gets extracted again.
            log.warn(f"Ignoring {path.name}: not a valid posting record ({type(err).__name__})")
            continue
        records[record.source.sha256] = (path, record)
    return records


def unique_path(jobs_dir, slug, sha):
    """data/jobs/<slug>.json, or <slug>-2.json if a different posting already has that slug."""
    path, n = Path(jobs_dir) / f"{slug}.json", 2
    while path.exists():
        try:
            if json.loads(path.read_text(encoding="utf-8"))["source"]["sha256"] == sha:
                return path
        except (ValueError, KeyError, OSError):
            return path
        path, n = Path(jobs_dir) / f"{slug}-{n}.json", n + 1
    return path


def reusable_research(record, known, today, log):
    key = skill_key(record.posting.company or "")
    previous = known.get(key)
    if previous and previous.status == "ok" and previous.researched_at.date() >= today - timedelta(days=RESEARCH_REUSE_DAYS):
        log.log(f"research:{record.slug[:24]}", f"Reusing research on {record.posting.company} "
                                                f"from {previous.researched_at.date()}")
        return previous
    return None


def synthesize_insights(ctx, records, stats):
    """The LLM's reading of the stats and postings. Returns (insights, error); a failure keeps the stats-only report."""
    system = load_prompt("market_analysis", N=len(records), TODAY=ctx.today.isoformat())
    user = (f"<stats>\n{stats.model_dump_json(indent=1)}\n</stats>\n\n"
            f"<postings>\n{compact_summaries(records, ctx.today)}\n</postings>")
    ctx.log.status(f"Writing the market analysis ({config.SYNTH_MODEL})...")
    try:
        insights = structured_call(ctx, "market", config.SYNTH_MODEL,
                                   [{"role": "system", "content": system}, {"role": "user", "content": user}],
                                   MarketInsights, temperature=0.3, max_tokens=config.SYNTH_MAX_TOKENS)
    except AppError as err:
        ctx.log.warn(f"Market insights failed, writing the stats-only report: {err}")
        return None, str(err)
    valid = {r.slug for r in records}
    dropped = []
    for points in (insights.skill_clusters, insights.role_patterns, insights.trends, insights.culture_expectations):
        for point in points:
            dropped += [s for s in point.evidence_slugs if s not in valid]
            point.evidence_slugs = [s for s in point.evidence_slugs if s in valid]
    if dropped and not ctx.mock:
        ctx.log.log("market", f"Dropped {len(dropped)} cited slug(s) that are not postings: {', '.join(dropped[:5])}")
    return insights, None


def process_postings(ctx, pdfs, existing):
    """Extract and research new postings; retry research that failed last time; skip the rest."""
    known_research = {skill_key(r.posting.company or ""): r.research for _, r in existing.values() if r.posting.company}
    processed = 0
    for pdf in pdfs:
        sha = sha256_file(pdf)
        if sha in existing:
            path, record = existing[sha]
            if record.research.status != "failed":
                ctx.log.status(f"Skipping {pdf.name}: already extracted as data/jobs/{path.name}")
                continue
            ctx.log.status(f"{pdf.name}: extracted before, but its research failed; retrying research only")
        else:
            ctx.log.status(f"Extracting {pdf.name}...")
            try:
                record = extract_posting(ctx, pdf)
            except BudgetExceeded:
                raise
            except AppError as err:
                # Not saved, so the next run tries this PDF again.
                ctx.log.warn(f"Skipping {pdf.name}: {err}")
                continue
            path = unique_path(ctx.paths.jobs_dir, record.slug, sha)
            record.slug = path.stem

        record.research = reusable_research(record, known_research, ctx.today, ctx.log) or research_company(ctx, record)
        if record.research.status == "ok":
            known_research[skill_key(record.posting.company or "")] = record.research
        write_json(path, record.model_dump(mode="json"))
        ctx.log.status(f"Saved {path.relative_to(config.ROOT)}")
        processed += 1
    return processed


def main():
    parser = argparse.ArgumentParser(prog="analyze_market",
                                     description="Phase 1: extract job posting PDFs and write the market analysis.")
    parser.add_argument("--jobs-dir", default=str(config.JOBS_INPUT_DIR),
                        help="folder of posting PDFs (default: input/jobs)")
    parser.add_argument("--force", action="store_true", help="rewrite the market analysis even if no posting changed")
    parser.add_argument("--dry-run", action="store_true", help="list what would be processed, with no API calls")
    runtime.add_common_args(parser, "market")
    args = parser.parse_args()
    if args.dry_run:
        args.mock = True  # no client, and nothing is called anyway

    try:
        ctx = llm.make_ctx(args)
    except AppError as err:
        fail(str(err))
    if args.dry_run:
        ctx.paths = config.output_paths(mock=False)

    jobs_dir = Path(args.jobs_dir)
    pdfs = sorted(p for p in jobs_dir.glob("*") if p.suffix.lower() == ".pdf")
    if not pdfs:
        fail(f"No PDF files in {jobs_dir}. Save each job posting as a PDF there first.")
    existing = load_records(ctx.paths.jobs_dir, ctx.log)
    shas = {pdf: sha256_file(pdf) for pdf in pdfs}
    new = [p for p in pdfs if shas[p] not in existing]
    retry = [p for p in pdfs if shas[p] in existing and existing[shas[p]][1].research.status == "failed"]
    ctx.log.status(f"Found {len(pdfs)} posting PDF(s): {len(new)} new, {len(pdfs) - len(new)} already extracted"
                   + (f", {len(retry)} needing a research retry" if retry else ""))
    if args.dry_run:
        for pdf in pdfs:
            state = "new" if pdf in new else "retry research" if pdf in retry else "skip (already extracted)"
            print(f"{state:28} {pdf.name}")
        return

    try:
        process_postings(ctx, pdfs, existing)
    except BudgetExceeded as err:
        ctx.log.warn(f"{err} Postings not reached are left for the next run.")
    except KeyboardInterrupt:
        print("\nCancelled. Postings already saved are kept.", file=sys.stderr)
        sys.exit(130)

    records = [record for _, record in load_records(ctx.paths.jobs_dir, ctx.log).values()]
    if not records:
        runtime.finish_run(ctx, "analyze_market")
        fail("no postings could be processed, so there is nothing to analyze.")
    if len(records) < MIN_POSTINGS:
        ctx.log.warn(f"Only {len(records)} posting(s); the assignment asks for at least {MIN_POSTINGS}.")
    records.sort(key=lambda r: r.slug)

    print_paths = [ctx.paths.market_json, ctx.paths.market_md]
    source_fp = fingerprint(records)
    if ctx.paths.market_json.exists() and not args.force:
        try:
            previous = json.loads(ctx.paths.market_json.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            previous = {}
        if previous.get("source_fingerprint") == source_fp:
            ctx.log.status("Market analysis is up to date (no new or changed postings); skipping it. "
                           "Use --force to rewrite it.")
            runtime.finish_run(ctx, "analyze_market")
            for path in print_paths:
                print(path.relative_to(config.ROOT))
            return

    stats = compute_stats(records, ctx.today)
    ctx.log.log("market", f"Stats: {stats.posting_count} postings, {len(stats.skills)} distinct skills; top: "
                          + ", ".join(f"{s.skill} ({s.required_count}+{s.preferred_count})" for s in stats.skills[:8]))
    try:
        insights, error = synthesize_insights(ctx, records, stats)
    except BudgetExceeded as err:
        insights, error = None, str(err)
    analysis = MarketAnalysis(
        generated_at=datetime.now(), source_fingerprint=source_fp,
        postings=[PostingRef(slug=r.slug, title=r.posting.title, company=r.posting.company) for r in records],
        stats=stats, insights=insights, insights_error=error,
        models={"extract": config.EXTRACT_MODEL, "research": config.AGENT_MODEL, "synthesis": config.SYNTH_MODEL},
        cost_usd=round(ctx.budget.cost, 6),
    )
    write_json(ctx.paths.market_json, analysis.model_dump(mode="json"))
    write_text(ctx.paths.market_md, render_market_md(analysis, records))
    runtime.finish_run(ctx, "analyze_market")
    for path in print_paths:
        print(path.relative_to(config.ROOT))


if __name__ == "__main__":
    main()
