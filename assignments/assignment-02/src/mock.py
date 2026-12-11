"""Canned model and tool output for --mock runs, so the pipeline can be exercised without API calls."""
import types
from datetime import date, datetime
from typing import Literal, get_args, get_origin

from pydantic import BaseModel

import schemas


def _build(annotation, name):
    origin = get_origin(annotation)
    if origin is Literal:
        values = get_args(annotation)
        return next((v for v in values if v != "not_listed"), values[0])
    if origin is types.UnionType or str(origin) == "typing.Union":
        options = [a for a in get_args(annotation) if a is not type(None)]
        return _build(options[0], name)
    if origin is list:
        return [_build(get_args(annotation)[0], name)]
    if origin is dict:
        return {}
    if isinstance(annotation, type):
        if issubclass(annotation, BaseModel):
            return fake_instance(annotation)
        # bool before int: bool is a subclass of int
        if annotation is bool:
            return False
        if annotation is int:
            return 1
        if annotation is float:
            return 1.0
        if annotation is str:
            return f"mock {name}"
        if annotation is datetime:
            return datetime.now()
        if annotation is date:
            return date.today()
        if annotation is dict:
            return {}
    raise TypeError(f"mock: unsupported annotation {annotation!r} for {name}")


def fake_instance(model_cls, overrides=None):
    values = {name: _build(field.annotation, name) for name, field in model_cls.model_fields.items()}
    values.update(overrides or {})
    return model_cls(**values)


def canned_search(query):
    return (
        f"Search results for: {query}\n"
        "1. Mock Company overview\n"
        "   URL: https://example.com/mock-result\n"
        "   Mock Company builds software for logistics teams and employs about 200 people.\n"
        "2. Mock Company careers\n"
        "   URL: https://example.com/mock-result\n"
        "   Open roles include co-op and intern positions."
    )


def tool_args(name):
    """Arguments for the one canned tool call a --mock agent makes."""
    return {"web_search": {"query": "Mock Company news and employee reviews"},
            "whois_lookup": {"domain": "example.com"}}[name]


def canned_whois(domain):
    return (f"{domain}: registered 1995-08-14 (31.3 years ago), expires 2027-08-13, "
            "registrar MOCK REGISTRAR, organization: REDACTED FOR PRIVACY, country: US")


if __name__ == "__main__":
    for cls in [*schemas.LLM_MODELS, schemas.JobRecord]:
        fake_instance(cls)
    print("mock OK")
