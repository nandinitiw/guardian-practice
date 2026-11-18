"""Thin Anthropic wrapper: streaming, JSON-with-validation, cost accounting.

Every caller must handle `LLMUnavailable` by falling back to scripted behaviour.
"""
from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterator
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from app.settings import settings

log = logging.getLogger("guardian.llm")
T = TypeVar("T", bound=BaseModel)

# USD per 1M tokens (input, output). Approximate list prices; used only for the cost guard.
PRICES = {
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-fable-5-1": (10.0, 50.0),
}


class LLMUnavailable(Exception):
    pass


def cost_of(model: str, usage: Any) -> float:
    pin, pout = PRICES.get(model, (4.0, 20.0))
    i = getattr(usage, "input_tokens", 0) or 0
    o = getattr(usage, "output_tokens", 0) or 0
    return (i * pin + o * pout) / 1_000_000


_client = None


def client():
    global _client
    if not settings.llm_enabled:
        raise LLMUnavailable("no API key (scripted mode)")
    if _client is None:
        import anthropic

        _client = anthropic.Anthropic(api_key=settings.anthropic_api_key, max_retries=3, timeout=120)
    return _client


def stream_text(model: str, system: str | list[dict], messages: list[dict], max_tokens: int = 4000,
                effort: str = "low", meter: dict | None = None) -> Iterator[str]:
    """Yield text deltas. On completion adds cost to meter['usd'] and tokens to meter['tokens']."""
    c = client()
    try:
        with c.messages.stream(model=model, max_tokens=max_tokens, system=system, messages=messages,
                               output_config={"effort": effort}) as stream:
            for text in stream.text_stream:
                yield text
            final = stream.get_final_message()
    except Exception as e:
        log.warning("llm stream failed: %s", type(e).__name__)
        raise LLMUnavailable(str(e)) from e
    if meter is not None:
        meter["usd"] = meter.get("usd", 0) + cost_of(model, final.usage)
        meter["tokens"] = meter.get("tokens", 0) + (final.usage.input_tokens or 0) + (final.usage.output_tokens or 0)


def complete_text(model: str, system: str, messages: list[dict], max_tokens: int = 4000,
                  effort: str = "low", meter: dict | None = None) -> str:
    return "".join(stream_text(model, system, messages, max_tokens, effort, meter))


def _extract_json(text: str) -> Any:
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    raw = m.group(1) if m else text[text.find("{"): text.rfind("}") + 1]
    return json.loads(raw)


def complete_json(model: str, system: str, messages: list[dict], schema: type[T], max_tokens: int = 8000,
                  effort: str = "low", meter: dict | None = None) -> T:
    """Ask for JSON, validate with Pydantic, retry once with the validation error appended."""
    msgs = list(messages)
    last_err = ""
    for _attempt in range(2):
        text = complete_text(model, system, msgs, max_tokens, effort, meter)
        try:
            return schema.model_validate(_extract_json(text))
        except (ValueError, ValidationError) as e:
            last_err = str(e)[:1500]
            msgs = msgs + [{"role": "assistant", "content": text},
                           {"role": "user", "content": f"Your output did not validate: {last_err}\n"
                                                       "Reply again with ONLY the corrected JSON object."}]
    raise LLMUnavailable(f"invalid JSON after retry: {last_err}")


def complete_with_tools(model: str, system: str | list[dict], messages: list[dict], tools: list[dict],
                        max_tokens: int = 16000, effort: str = "low", meter: dict | None = None
                        ) -> tuple[str, list[dict]]:
    """One non-streaming call with client tools. Returns (text, [{name, input}]). Tools are not executed here."""
    c = client()
    try:
        resp = c.messages.create(model=model, max_tokens=max_tokens, system=system, messages=messages,
                                 tools=tools, tool_choice={"type": "auto"}, output_config={"effort": effort})
    except Exception as e:  # noqa: BLE001
        log.warning("llm tool call failed: %s", type(e).__name__)
        raise LLMUnavailable(str(e)) from e
    if meter is not None:
        meter["usd"] = meter.get("usd", 0) + cost_of(model, resp.usage)
    if resp.stop_reason == "refusal":
        raise LLMUnavailable("model declined the request")
    text = "".join(b.text for b in resp.content if b.type == "text")
    calls = [{"name": b.name, "input": b.input} for b in resp.content if b.type == "tool_use"]
    return text, calls
