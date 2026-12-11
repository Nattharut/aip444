"""Logging, errors and the per-run context shared by all three CLIs."""
import json
import os
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

import config


class AppError(Exception):
    """A failure with a message meant for the user."""


class BudgetExceeded(AppError):
    """The run reached its --max-cost ceiling; callers stop calling models and keep what they have."""


def fail(message):
    print(f"Error: {redact(message)}", file=sys.stderr)
    sys.exit(1)


def redact(text):
    """Scrub API key values from anything printed or written, in case an error message echoes one."""
    text = str(text)
    for name in ("OPENROUTER_API_KEY", "TAVILY_API_KEY"):
        value = os.getenv(name)
        if value and len(value) >= 8:
            text = text.replace(value, f"[{name} redacted]")
    return text


def preview(text, max_chars=400):
    text = " ".join(str(text).split())
    return text if len(text) <= max_chars else text[:max_chars] + f"... (+{len(text) - max_chars} chars)"


@dataclass
class Logger:
    debug: bool
    started: float = field(default_factory=time.monotonic)

    def log(self, tag, message):
        """Debug-only detail. Everything goes to stderr; stdout is only for output paths."""
        if self.debug:
            elapsed = time.monotonic() - self.started
            print(f"[{elapsed:7.1f}s] [DEBUG] [{tag}] {redact(message)}", file=sys.stderr, flush=True)

    def status(self, message):
        """Progress shown with or without --debug."""
        if self.debug:
            elapsed = time.monotonic() - self.started
            print(f"[{elapsed:7.1f}s] [INFO] {redact(message)}", file=sys.stderr, flush=True)
        else:
            print(redact(message), file=sys.stderr, flush=True)

    def warn(self, message):
        elapsed = time.monotonic() - self.started
        prefix = f"[{elapsed:7.1f}s] [WARN] " if self.debug else "Warning: "
        print(prefix + redact(message), file=sys.stderr, flush=True)


@dataclass
class Counters:
    searches: int = 0
    whois_lookups: int = 0


@dataclass
class Ctx:
    """Everything a phase needs: the model client, logging, spending, and where to write."""
    log: Logger
    budget: object  # llm.Budget
    client: object  # openai.OpenAI, or None in --mock runs
    mock: bool
    paths: config.Paths
    today: object  # datetime.date
    counters: Counters = field(default_factory=Counters)


def add_common_args(parser, phase):
    parser.add_argument("--debug", "--verbose", "-v", dest="debug", action="store_true",
                        help="log extraction decisions, tool calls, LLM calls and scoring to stderr "
                             "(same as LOG_LEVEL=debug)")
    parser.add_argument("--mock", action="store_true",
                        help="no API calls: canned model and tool output, written under .mock-out/")
    parser.add_argument("--max-cost", type=float, default=config.MAX_COST[phase],
                        help=f"stop calling models once this run has spent this many USD "
                             f"(default {config.MAX_COST[phase]:.2f})")


def load_env():
    # find_dotenv() searches up from this file, so the repository-root .env works,
    # and so does an assignment-02/.env for someone who clones only this folder.
    load_dotenv(find_dotenv())


def debug_enabled(args):
    return args.debug or os.getenv("LOG_LEVEL", "").lower() == "debug"


def write_json(path, data):
    """Write via a temp file so a crash never leaves a half-written JSON that later runs trust."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def finish_run(ctx, command):
    """Print the run's cost and append it to data/run-log.jsonl, which the reflection's spending figures come from."""
    b = ctx.budget
    summary = (f"{b.requests} LLM requests, {b.prompt_tokens:,} tokens in, {b.completion_tokens:,} out, "
               f"${b.cost:.4f}; {ctx.counters.searches} web searches, {ctx.counters.whois_lookups} WHOIS lookups")
    ctx.log.status(f"Run summary: {summary}")
    record = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "command": command,
        "mock": ctx.mock,
        "requests": b.requests,
        "prompt_tokens": b.prompt_tokens,
        "completion_tokens": b.completion_tokens,
        "cost_usd": round(b.cost, 6),
        "searches": ctx.counters.searches,
        "whois_lookups": ctx.counters.whois_lookups,
        "models": sorted(b.models),
    }
    ctx.paths.run_log.parent.mkdir(parents=True, exist_ok=True)
    with open(ctx.paths.run_log, "a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
