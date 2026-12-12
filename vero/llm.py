"""One place that calls the model, so the team and the baseline use the same model, settings and accounting.

Every agent asks for a fixed pydantic shape (structured outputs). Three ways to run, picked from .env:
  1. ANTHROPIC_API_KEY             -> Claude on Anthropic's API (claude-opus-5-5), with refusal fallbacks
  2. AZURE_FOUNDRY_KEY + ENDPOINT  -> the hackathon's Azure AI Foundry resource. Its deployments are OpenAI
                                      models (gpt-6.2-sol by default); a VERO_MODEL starting with 'claude' uses
                                      a Claude deployment there instead, if the organisers add one
  3. neither                       -> an `ant auth login` sign-in
Tests swap in a fake with set_client().
"""
from __future__ import annotations

import os
import time
from typing import TypeVar

import anthropic
from dotenv import dotenv_values
from pydantic import BaseModel

from .paths import ROOT
from .trace import Trace

T = TypeVar("T", bound=BaseModel)
CLAUDE_MODEL = "claude-opus-5-5"
AZURE_MODEL = "gpt-6.2-sol"
_client = None


def set_client(client) -> None:
    global _client
    _client = client


def _env() -> dict:
    return dotenv_values(ROOT / ".env")


def backend() -> str:
    env = _env()
    if env.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    if env.get("AZURE_FOUNDRY_KEY") and env.get("AZURE_FOUNDRY_ENDPOINT"):
        return "azure-claude" if model().startswith("claude") else "azure-openai"
    return "anthropic"


def model() -> str:
    m = os.environ.get("VERO_MODEL") or _env().get("VERO_MODEL")
    if m:
        return m
    env = _env()
    return AZURE_MODEL if not env.get("ANTHROPIC_API_KEY") and env.get("AZURE_FOUNDRY_KEY") else CLAUDE_MODEL


def effort() -> str:
    return os.environ.get("VERO_EFFORT") or _env().get("VERO_EFFORT") or "medium"


def client():
    global _client
    if _client is None:
        env, b = _env(), backend()
        if b == "anthropic" and env.get("ANTHROPIC_API_KEY"):
            _client = anthropic.Anthropic(api_key=env["ANTHROPIC_API_KEY"], base_url="https://api.anthropic.com", timeout=300)
        elif b == "azure-claude":
            resource = env["AZURE_FOUNDRY_ENDPOINT"].split("//")[-1].split(".")[0]
            _client = anthropic.AnthropicFoundry(api_key=env["AZURE_FOUNDRY_KEY"], resource=resource, timeout=300)
        elif b == "azure-openai":
            from openai import OpenAI
            _client = OpenAI(base_url=env["AZURE_FOUNDRY_ENDPOINT"].rstrip("/") + "/openai/v1/",
                             api_key=env["AZURE_FOUNDRY_KEY"], max_retries=3, timeout=120)
        else:
            # A shell key that isn't an Anthropic key (e.g. a local proxy's placeholder) would shadow the sign-in.
            if not os.environ.get("ANTHROPIC_API_KEY", "").startswith("sk-ant-"):
                os.environ.pop("ANTHROPIC_API_KEY", None)
                os.environ.pop("ANTHROPIC_BASE_URL", None)
            _client = anthropic.Anthropic()
    return _client


def describe() -> str:
    where = {"anthropic": "Anthropic API", "azure-claude": "Azure AI Foundry", "azure-openai": "Azure AI Foundry"}[backend()]
    return f"{model()} · {effort()} effort · {where}"


def _openai(c, system: str, prompt: str, schema: type[T]) -> tuple[T | None, int, str]:
    r = c.responses.parse(model=model(), instructions=system, input=prompt, text_format=schema,
                          reasoning={"effort": effort()}, max_output_tokens=16000)
    for item in r.output:
        for part in getattr(item, "content", None) or []:
            if getattr(part, "type", "") == "refusal":
                raise RuntimeError(f"the model declined: {part.refusal}")
    tokens = (r.usage.input_tokens or 0) + (r.usage.output_tokens or 0) if r.usage else 0
    return r.output_parsed, tokens, r.status


def _claude(c, system: str, prompt: str, schema: type[T]) -> tuple[T | None, int, str]:
    common = dict(model=model(), max_tokens=16000, output_config={"effort": effort()}, system=system,
                  messages=[{"role": "user", "content": prompt}], output_format=schema)
    try:
        if isinstance(c, anthropic.AnthropicFoundry):   # Foundry has no server-side refusal fallbacks
            r = c.messages.parse(**common)
        else:
            r = c.beta.messages.parse(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **common)
    except anthropic.NotFoundError as e:
        if isinstance(c, anthropic.AnthropicFoundry):
            raise RuntimeError(f"The Azure resource has no deployment called '{model()}'. Ask the organisers to "
                               f"deploy it, or leave VERO_MODEL empty to use {AZURE_MODEL}.") from e
        raise
    if r.stop_reason == "refusal":
        raise RuntimeError("the model declined this request")
    return r.parsed_output, (r.usage.input_tokens or 0) + (r.usage.output_tokens or 0), r.stop_reason


def ask_plain(system: str, prompt: str, schema: type[T], who: str = "model") -> tuple[T, int]:
    """One structured call with no trace. Returns the answer and the tokens used."""
    c = client()
    out, tokens, stop = (_openai if hasattr(c, "responses") else _claude)(c, system, prompt, schema)
    if out is None:
        raise RuntimeError(f"{who}: no structured answer (stopped: {stop})")
    return out, tokens


def ask(trace: Trace, agent: str, system: str, prompt: str, schema: type[T], note: str = "") -> T:
    """One structured call. Logs the time and tokens to the trace."""
    t0 = time.time()
    out, tokens = ask_plain(system, prompt, schema, agent)
    trace.log(agent, "call", note, ms=round((time.time() - t0) * 1000), tokens=tokens)
    return out
