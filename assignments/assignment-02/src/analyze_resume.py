#!/usr/bin/env python3
"""Phase 2: parse the resume, compare it with the Phase 1 market analysis, and write a triaged gap analysis.

Usage:
    python src/analyze_resume.py                       # the one PDF/DOCX in input/resume/
    python src/analyze_resume.py path/to/resume.pdf --debug
"""
import argparse
import sys
from datetime import datetime
from pathlib import Path

import config
import llm
import runtime
from documents import sha256_file
from gaps import match_table, render_gap_md, run_gap_agent, validate_gaps
from resume import extract_resume
from runtime import AppError, fail, write_json, write_text
from schemas import GapAnalysisRecord, MarketAnalysis, ResumeRecord


def find_resume(arg):
    if arg:
        return Path(arg)
    files = sorted(p for p in config.RESUME_INPUT_DIR.glob("*") if p.suffix.lower() in (".pdf", ".docx"))
    if len(files) != 1:
        found = ", ".join(p.name for p in files) or "none"
        fail(f"Put exactly one resume (PDF or DOCX) in input/resume/, or pass its path. Found: {found}.")
    return files[0]


def load_market(ctx):
    if not ctx.paths.market_json.exists() or not ctx.paths.market_md.exists():
        fail("No market analysis yet. Run Phase 1 first: python src/analyze_market.py")
    try:
        market = MarketAnalysis.model_validate_json(ctx.paths.market_json.read_text(encoding="utf-8"))
    except ValueError as err:
        fail(f"{ctx.paths.market_json.name} is not a valid market analysis ({type(err).__name__}). "
             "Rerun Phase 1 with --force.")
    return market, ctx.paths.market_md.read_text(encoding="utf-8")


def load_or_extract_resume(ctx, path, refresh):
    """Reuse resume.json when the resume file hasn't changed, so a rerun only redoes the gap analysis."""
    sha = sha256_file(path)
    if ctx.paths.resume_json.exists() and not refresh:
        try:
            record = ResumeRecord.model_validate_json(ctx.paths.resume_json.read_text(encoding="utf-8"))
        except ValueError:
            record = None
        if record and record.source.sha256 == sha:
            ctx.log.status(f"Resume unchanged; reusing {ctx.paths.resume_json.relative_to(config.ROOT)}")
            return record
    record = extract_resume(ctx, path)
    write_json(ctx.paths.resume_json, record.model_dump(mode="json"))
    ctx.log.status(f"Saved {ctx.paths.resume_json.relative_to(config.ROOT)}")
    return record


def main():
    parser = argparse.ArgumentParser(prog="analyze_resume",
                                     description="Phase 2: resume gap analysis against the Phase 1 market analysis.")
    parser.add_argument("resume", nargs="?", help="resume PDF or DOCX (default: the one file in input/resume/)")
    parser.add_argument("--refresh", action="store_true", help="parse the resume again even if it hasn't changed")
    runtime.add_common_args(parser, "resume")
    args = parser.parse_args()

    path = find_resume(args.resume)
    try:
        ctx = llm.make_ctx(args)
        market, market_md = load_market(ctx)
        record = load_or_extract_resume(ctx, path, args.refresh)
    except AppError as err:
        fail(str(err))
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        sys.exit(130)

    rows = match_table(record.resume, market.stats)
    ctx.log.log("gaps", "Match table: " + "; ".join(f"{r.skill} {r.postings_pct:g}% {r.status}" for r in rows))
    ctx.log.status(f"Analyzing gaps against {market.stats.posting_count} postings "
                   f"({config.AGENT_MODEL} researching, {config.SYNTH_MODEL} writing)...")
    try:
        analysis, trace = run_gap_agent(ctx, record.resume, market_md, rows, market.stats.posting_count)
    except AppError as err:
        runtime.finish_run(ctx, "analyze_resume")
        fail(f"the gap analysis failed: {err} (resume.json was saved; rerun to retry the gap analysis only)")
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        sys.exit(130)
    validate_gaps(analysis, trace.seen_urls, ctx.log)

    gap_record = GapAnalysisRecord(
        generated_at=datetime.now(), resume_sha256=record.source.sha256, market_fingerprint=market.source_fingerprint,
        model=f"{config.AGENT_MODEL} (research) + {config.SYNTH_MODEL} (analysis)",
        queries=[c["arguments"].get("query", "") for c in trace.tool_calls if c["name"] == "web_search"],
        match_table=rows, analysis=analysis, cost_usd=round(ctx.budget.cost, 6),
    )
    write_json(ctx.paths.gap_json, gap_record.model_dump(mode="json"))
    write_text(ctx.paths.gap_md, render_gap_md(gap_record))
    runtime.finish_run(ctx, "analyze_resume")
    for out in (ctx.paths.resume_json, ctx.paths.gap_json, ctx.paths.gap_md):
        print(out.relative_to(config.ROOT))


if __name__ == "__main__":
    main()
