"""OpenRouter calls: retries, cost ceiling, strict structured outputs, and the tool-using agent loop."""
import json
import os
import random
import re
import time
from dataclasses import dataclass, field

from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI, RateLimitError
from pydantic import ValidationError

import config
import mock
from runtime import AppError, BudgetExceeded, preview
from schemas import strict_schema
from tools import TOOL_SPECS, run_tool

URL = re.compile(r"https?://[^\s\"'<>)\]]+")


@dataclass
class Budget:
    max_cost: float
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost: float = 0.0
    requests: int = 0
    models: set = field(default_factory=set)

    def check(self, tag):
        if self.cost >= self.max_cost:
            raise BudgetExceeded(f"{tag}: this run reached its ${self.max_cost:.2f} cost ceiling "
                                 f"(spent ${self.cost:.4f}); skipping further model calls.")

    def add(self, usage, model):
        self.requests += 1
        self.models.add(model)
        if usage is None:
            return 0.0
        self.prompt_tokens += usage.prompt_tokens or 0
        self.completion_tokens += usage.completion_tokens or 0
        # OpenRouter adds the dollar cost of each request to usage when asked.
        cost = float((usage.model_extra or {}).get("cost") or 0)
        self.cost += cost
        return cost


def make_client():
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise AppError("OPENROUTER_API_KEY is not set. Copy .env.example to .env (here or at the repository root) "
                       "and fill it in, or run with --mock.")
    return OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=api_key,
        timeout=config.REQUEST_TIMEOUT_SECONDS,
        max_retries=0,  # create() retries with its own backoff and logging
    )


def make_ctx(args):
    """Build the run context for a CLI: env, logger, spending ceiling, client and output paths."""
    import runtime
    runtime.load_env()
    log = runtime.Logger(debug=runtime.debug_enabled(args))
    client = None if args.mock else make_client()
    ctx = runtime.Ctx(log=log, budget=Budget(max_cost=args.max_cost), client=client, mock=args.mock,
                      paths=config.output_paths(mock=args.mock), today=config.today())
    log.log("run", f"today={ctx.today} mock={ctx.mock} max_cost=${args.max_cost:.2f} "
                   f"models: extract={config.EXTRACT_MODEL} agent={config.AGENT_MODEL} synth={config.SYNTH_MODEL}")
    return ctx


def load_prompt(name, **values):
    """Read src/prompts/<name>.md and fill {{KEY}} placeholders."""
    text = (config.PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", str(value))
    return text


def create(ctx, tag, **kwargs):
    """chat.completions.create with exponential backoff on rate limits and server errors."""
    extra = kwargs.setdefault("extra_body", {})
    extra.setdefault("usage", {"include": True})
    # require_parameters: route only to providers that support every parameter
    # sent (tools, response_format), not one that silently ignores them.
    extra.setdefault("provider", {"require_parameters": True})
    for attempt in range(config.MAX_RETRIES + 1):
        ctx.budget.check(tag)
        try:
            response = ctx.client.chat.completions.create(**kwargs)
        except (RateLimitError, APIConnectionError, APITimeoutError, APIStatusError) as err:
            status = getattr(err, "status_code", None)
            retryable = status is None or status == 429 or status >= 500
            if not retryable:
                raise AppError(f"{tag}: OpenRouter rejected the request (HTTP {status}): {err.message}") from err
            reason = f"HTTP {status}" if status else type(err).__name__
        else:
            cost = ctx.budget.add(response.usage, kwargs["model"])
            if response.choices:
                usage = response.usage
                ctx.log.log(tag, f"LLM call: {response.model}, "
                                 f"{usage.prompt_tokens if usage else '?'} tokens in / "
                                 f"{usage.completion_tokens if usage else '?'} out, ${cost:.5f}, "
                                 f"finish={response.choices[0].finish_reason}")
                return response
            # OpenRouter can return HTTP 200 with an error object and no choices,
            # usually an upstream provider failing.
            reason = str((response.model_extra or {}).get("error", "no choices in response"))

        if attempt == config.MAX_RETRIES:
            raise AppError(f"{tag}: gave up after {config.MAX_RETRIES + 1} attempts ({reason}). OpenRouter may be "
                           "rate-limiting this key or the model may be down; wait a minute and try again.")
        delay = 2 ** (attempt + 1) + random.uniform(0, 1)
        ctx.log.log(tag, f"Request failed ({reason}); retrying in {delay:.1f}s "
                         f"(attempt {attempt + 2}/{config.MAX_RETRIES + 1})")
        time.sleep(delay)


def parse_json(text, schema, log, tag):
    text = (text or "").strip()
    fenced = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.DOTALL)
    if fenced:
        # Strict json_schema output should never be fenced; if it is, the
        # provider ignored response_format, which is worth knowing about.
        log.log(tag, "Warning: structured output arrived inside a Markdown fence; stripped it")
        text = fenced.group(1)
    return schema.model_validate_json(text)


def structured_call(ctx, tag, model, messages, schema, temperature, max_tokens, reasoning=None):
    """One call with a strict JSON-schema response format, validated against the Pydantic model.

    A validation failure is retried once with the error fed back. A response cut
    off by max_tokens is retried once with double the limit, because reasoning
    models can spend most of the limit thinking.
    """
    if ctx.mock:
        ctx.log.log(tag, f"[mock] structured output {schema.__name__} from {model}")
        return mock.fake_instance(schema)

    response_format = {
        "type": "json_schema",
        "json_schema": {"name": schema.__name__.lower(), "strict": True, "schema": strict_schema(schema)},
    }
    messages = list(messages)
    for attempt in range(2):
        response = create(ctx, tag, model=model, messages=messages, temperature=temperature,
                          max_tokens=max_tokens, response_format=response_format,
                          extra_body={"reasoning": reasoning} if reasoning else {})
        choice = response.choices[0]
        content = choice.message.content
        if choice.finish_reason == "length" and attempt == 0:
            max_tokens *= 2
            ctx.log.log(tag, f"Output cut off at the token limit; retrying with max_tokens={max_tokens}")
            continue
        try:
            parsed = parse_json(content, schema, ctx.log, tag)
        except ValidationError as err:
            first = err.errors()[0]
            problem = f"{'.'.join(str(p) for p in first['loc'])}: {first['msg']}" if first["loc"] else first["msg"]
            ctx.log.log(tag, f"Structured output validation: failed ({problem}); "
                             f"finish={choice.finish_reason}; output: {preview(content or '', 300)}")
            if attempt == 1:
                raise AppError(f"{tag}: the model did not return valid {schema.__name__} JSON "
                               f"after a retry ({problem}).") from err
            messages += [
                {"role": "assistant", "content": content or ""},
                {"role": "user", "content": f"Your output failed validation: {problem}. "
                                            "Return the corrected JSON object only."},
            ]
            continue
        ctx.log.log(tag, f"Structured output validation: passed ({schema.__name__})")
        return parsed
    raise AppError(f"{tag}: the model's output was cut off twice at the token limit.")


@dataclass
class AgentTrace:
    tool_calls: list = field(default_factory=list)  # {"name", "arguments", "summary"}
    seen_urls: set = field(default_factory=set)
    notes: str = ""


def run_agent(ctx, tag, model, system, user, tools, schema, max_rounds, max_tool_calls,
              final_instruction, temperature=0.2, final_model=None, final_max_tokens=None, force_first_tool=True,
              final_reasoning=None):
    """Investigate with tools, then answer in the schema. Returns (parsed, AgentTrace).

    Two phases, as in assignment 1: providers enforce a response schema with
    constrained decoding, which makes a tool call impossible, so a model given
    tools and a schema together answers without looking anything up. Phase A
    is the tool loop with no schema; phase B is one strict structured call
    with no tools, given the whole investigation as text so a different
    (stronger) model can write the final answer.
    """
    specs = [TOOL_SPECS[name] for name in tools]
    trace = AgentTrace()
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    transcript = []

    if ctx.mock:
        args = mock.tool_args(tools[0])
        ctx.log.log(tag, f"[mock] tool call {tools[0]}({json.dumps(args)})")
        result, summary = run_tool(ctx, tools[0], args)
        trace.tool_calls.append({"name": tools[0], "arguments": args, "summary": summary})
        return mock.fake_instance(schema), trace

    for round_number in range(max_rounds):
        # Round 1 must search: models otherwise sometimes answer from memory,
        # which is exactly what the research step exists to avoid.
        choice = "required" if force_first_tool and round_number == 0 else "auto"
        response = create(ctx, tag, model=model, messages=messages, tools=specs, tool_choice=choice,
                          temperature=temperature, max_tokens=config.AGENT_MAX_TOKENS,
                          extra_body={"reasoning": config.AGENT_REASONING})
        message = response.choices[0].message
        if message.content and message.content.strip():
            trace.notes = message.content.strip()
            ctx.log.log(tag, f"Agent says: {preview(message.content, 300)}")
        if not message.tool_calls:
            ctx.log.log(tag, f"Done investigating after {round_number} tool round(s)")
            break
        assistant = {"role": "assistant", "content": message.content or "",
                     "tool_calls": [call.model_dump() for call in message.tool_calls]}
        # Some providers (Gemini) need their reasoning passed back with tool calls.
        reasoning = (message.model_extra or {}).get("reasoning_details")
        if reasoning:
            assistant["reasoning_details"] = reasoning
        messages.append(assistant)
        for call in message.tool_calls:
            name, raw = call.function.name, call.function.arguments or "{}"
            try:
                args = json.loads(raw)
                if not isinstance(args, dict):
                    raise ValueError
            except ValueError:
                result, summary, args = f"Error: arguments must be a JSON object, got {raw!r}.", "bad arguments", {}
            else:
                if len(trace.tool_calls) >= max_tool_calls:
                    result = "Error: tool budget for this step is used up. Finish with what you have."
                    summary = "refused: tool budget used up"
                else:
                    ctx.log.log(tag, f"Tool call: {name}({json.dumps(args, ensure_ascii=False)})")
                    result, summary = run_tool(ctx, name, args)
            ctx.log.log(tag, f"Tool result: {name} -> {summary}")
            trace.tool_calls.append({"name": name, "arguments": args, "summary": summary})
            trace.seen_urls.update(u.rstrip(".,;") for u in URL.findall(result))
            transcript.append(f'<tool_call name="{name}" arguments=\'{json.dumps(args, ensure_ascii=False)}\'>\n'
                              f"{result}\n</tool_call>")
            messages.append({"role": "tool", "tool_call_id": call.id, "content": result})
    else:
        ctx.log.log(tag, f"Tool round limit ({max_rounds}) reached; moving to the final answer")

    final_messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user + "\n\n<investigation>\n" + ("\n\n".join(transcript) or "(no tool results)")
                                    + ("\n\n<your_notes>\n" + trace.notes + "\n</your_notes>" if trace.notes else "")
                                    + "\n</investigation>\n\n" + final_instruction},
    ]
    parsed = structured_call(ctx, tag, final_model or model, final_messages, schema, temperature,
                             final_max_tokens or config.SYNTH_MAX_TOKENS, reasoning=final_reasoning)
    return parsed, trace


if __name__ == "__main__":
    # Self-test: python src/llm.py [--mock]. One tiny structured call (< $0.001).
    import sys

    from pydantic import BaseModel, ConfigDict

    import runtime

    class Check(BaseModel):
        model_config = ConfigDict(extra="forbid")
        capital: str
        population_millions: float | None

    runtime.load_env()
    use_mock = "--mock" in sys.argv
    model = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--model=")), config.EXTRACT_MODEL)
    ctx = runtime.Ctx(log=runtime.Logger(debug=True), budget=Budget(max_cost=0.01),
                      client=None if use_mock else make_client(), mock=use_mock,
                      paths=config.output_paths(mock=True), today=config.today())
    try:
        result = structured_call(ctx, "selftest", model,
                                 [{"role": "user", "content": "What is the capital of Canada and its city population?"}],
                                 Check, 0, 500)
    except AppError as err:
        runtime.fail(str(err))
    print(result.model_dump_json())
    print(f"cost ${ctx.budget.cost:.6f}, {ctx.budget.requests} request(s)")
