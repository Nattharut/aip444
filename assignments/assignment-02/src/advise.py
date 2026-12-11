#!/usr/bin/env python3
"""Phase 3: application advisor. One new posting PDF -> legitimacy check, fit score and an HTML application report.

Usage:
    python src/advise.py input/advise/posting.pdf --debug
    python src/advise.py posting.pdf --output reports/runs/second-run.html
    python src/advise.py --from-json data/advice/<run>.json     # re-render a saved run, no API calls
"""
import argparse
import sys
from datetime import datetime
from pathlib import Path

import config
import llm
import runtime
from analyze_market import load_records
from documents import read_document, sha256_file
from extract import current_age, extract_posting
from fit import assess_fit
from legitimacy import assess_legitimacy
from report_content import generate_advice
from report_html import render
from research import research_company
from runtime import AppError, fail, write_json, write_text
from schemas import ApplicationReport, GapAnalysisRecord, MarketAnalysis, ResumeRecord


def load_optional(path, model, what, warnings, log):
    """Earlier-phase output. Missing or corrupt files are a warning in the report, not a crash."""
    if not path.exists():
        warnings.append(f"{what} unavailable: {path.relative_to(config.ROOT)} not found (run that phase first).")
        log.warn(warnings[-1])
        return None
    try:
        return model.model_validate_json(path.read_text(encoding="utf-8"))
    except ValueError as err:
        warnings.append(f"{what} unavailable: {path.name} is not valid ({type(err).__name__}).")
        log.warn(warnings[-1])
        return None


def rerender(args):
    try:
        report = ApplicationReport.model_validate_json(Path(args.from_json).read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        fail(f"cannot load {args.from_json}: {type(err).__name__}: {err}")
    output = Path(args.output) if args.output else config.output_paths().report_html
    write_text(output, render(report))
    print(output)


def advise(ctx, pdf, output):
    warnings = []
    log = ctx.log
    resume = load_optional(ctx.paths.resume_json, ResumeRecord, "Resume", warnings, log)
    if resume is None:
        fail("Phase 3 needs your parsed resume. Run Phase 2 first: python src/analyze_resume.py")
    market = load_optional(ctx.paths.market_json, MarketAnalysis, "Market analysis", warnings, log)
    gaps = load_optional(ctx.paths.gap_json, GapAnalysisRecord, "Gap analysis", warnings, log)
    market_md = ctx.paths.market_md.read_text(encoding="utf-8") if ctx.paths.market_md.exists() else ""
    gap_md = ctx.paths.gap_md.read_text(encoding="utf-8") if ctx.paths.gap_md.exists() else ""
    if gaps is not None and gaps.resume_sha256 != resume.source.sha256:
        log.warn("The gap analysis was made from a different resume version; rerun Phase 2 to refresh it.")

    known = {sha for sha in load_records(ctx.paths.jobs_dir, log)}
    if sha256_file(pdf) in known:
        warnings.append("This posting is already in your Phase 1 set; the advisor is meant for new postings.")
        log.warn(warnings[-1])

    # Extraction is the one step without a fallback: with no posting there is nothing to report on.
    ctx.log.status(f"Extracting {pdf.name}...")
    record = extract_posting(ctx, pdf)
    text = read_document(pdf)["text"]
    record.age.posting_age_days = current_age(record, ctx.today)

    record.research = research_company(ctx, record)
    if record.research.status != "ok":
        warnings.append(f"Company research unavailable: {record.research.error or record.research.status}.")

    legitimacy = assess_legitimacy(ctx, record, text, market)
    if legitimacy.error:
        warnings.append(f"Legitimacy agent unavailable: {legitimacy.error}")

    fit = advice = None
    try:
        fit = assess_fit(ctx, record.posting, resume.resume)
    except AppError as err:
        warnings.append(f"Fit assessment unavailable: {err}")
        log.warn(warnings[-1])
    try:
        advice = generate_advice(ctx, record, resume.resume, legitimacy, fit, market_md, gap_md)
    except AppError as err:
        warnings.append(f"Advice (resume, cover letter, interview prep) unavailable: {err}")
        log.warn(warnings[-1])

    report = ApplicationReport(
        generated_at=datetime.now(), posting=record, legitimacy=legitimacy, fit=fit, advice=advice, warnings=warnings,
        cost_usd=round(ctx.budget.cost, 6),
        models={"extract": config.EXTRACT_MODEL, "agents": config.AGENT_MODEL, "synthesis": config.SYNTH_MODEL},
    )
    run_json = ctx.paths.advice_dir / f"{record.slug}-{datetime.now():%Y%m%d-%H%M%S}.json"
    write_json(run_json, report.model_dump(mode="json"))
    write_text(output, render(report))
    log.status(f"Verdict: {legitimacy.final_verdict.upper()}; fit: "
               + (f"{fit.score}% ({fit.band})" if fit else "unavailable") + f"; {len(warnings)} warning(s)")
    return run_json


def main():
    parser = argparse.ArgumentParser(prog="advise", description="Phase 3: application report for one new posting.")
    parser.add_argument("posting", nargs="?", help="the new job posting as a PDF")
    parser.add_argument("--output", help="HTML report path (default: reports/application-report.html)")
    parser.add_argument("--from-json", help="re-render a saved run from data/advice/ without any API calls")
    runtime.add_common_args(parser, "advise")
    args = parser.parse_args()
    if args.from_json:
        return rerender(args)
    if not args.posting:
        parser.error("give the posting PDF, or --from-json to re-render a saved run")
    pdf = Path(args.posting)
    if not pdf.is_file():
        fail(f"{pdf} not found.")

    try:
        ctx = llm.make_ctx(args)
        output = Path(args.output) if args.output else ctx.paths.report_html
        run_json = advise(ctx, pdf, output)
    except AppError as err:
        fail(str(err))
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        sys.exit(130)
    runtime.finish_run(ctx, f"advise {pdf.name}")
    for path in (run_json, output.resolve()):
        print(path.relative_to(config.ROOT) if path.is_relative_to(config.ROOT) else path)


if __name__ == "__main__":
    main()
