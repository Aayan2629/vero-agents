"""One place that calls Claude, so the team and the baseline use the same model, settings and accounting.

Messages API with structured outputs (each agent returns a fixed pydantic shape) and server-side refusal
fallbacks. Tests swap in a fake with set_client().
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
MODEL = "claude-opus-5-5"
EFFORT = os.environ.get("VERO_EFFORT") or "medium"
_client = None


def set_client(client) -> None:
    global _client
    _client = client


def backend() -> str:
    env = dotenv_values(ROOT / ".env")
    if env.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    if env.get("AZURE_FOUNDRY_KEY") and env.get("AZURE_FOUNDRY_ENDPOINT"):
        return "azure"
    return "anthropic"


def client():
    """Where the model runs, in order: an ANTHROPIC_API_KEY in .env (Anthropic's own API); the hackathon's Azure AI
    Foundry resource (AZURE_FOUNDRY_KEY and AZURE_FOUNDRY_ENDPOINT in .env), where the deployment name must equal the
    model name; then an `ant auth login` sign-in. A shell key that isn't an Anthropic key (e.g. a local proxy's
    placeholder) is ignored."""
    global _client
    if _client is None:
        env = dotenv_values(ROOT / ".env")
        key = env.get("ANTHROPIC_API_KEY") or ""
        if key:
            _client = anthropic.Anthropic(api_key=key, base_url="https://api.anthropic.com")
        elif backend() == "azure":
            resource = env["AZURE_FOUNDRY_ENDPOINT"].split("//")[-1].split(".")[0]
            _client = anthropic.AnthropicFoundry(api_key=env["AZURE_FOUNDRY_KEY"], resource=resource)
        else:
            if not os.environ.get("ANTHROPIC_API_KEY", "").startswith("sk-ant-"):
                os.environ.pop("ANTHROPIC_API_KEY", None)
                os.environ.pop("ANTHROPIC_BASE_URL", None)
            _client = anthropic.Anthropic()
    return _client


def ask(trace: Trace, agent: str, system: str, prompt: str, schema: type[T], note: str = "") -> T:
    """One structured call. Logs the time and tokens to the trace."""
    t0 = time.time()
    model = os.environ.get("VERO_MODEL") or MODEL
    common = dict(model=model, max_tokens=16000, output_config={"effort": os.environ.get("VERO_EFFORT") or EFFORT},
                  system=system, messages=[{"role": "user", "content": prompt}], output_format=schema)
    c = client()
    try:
        if isinstance(c, anthropic.AnthropicFoundry):   # Foundry has no server-side refusal fallbacks
            r = c.messages.parse(**common)
        else:
            r = c.beta.messages.parse(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **common)
    except anthropic.NotFoundError as e:
        if isinstance(c, anthropic.AnthropicFoundry):
            raise RuntimeError(f"The Azure resource has no deployment called '{model}'. Ask the organisers to deploy it "
                               f"(it's in their catalogue), or set VERO_MODEL to a Claude deployment that exists.") from e
        raise
    if r.stop_reason == "refusal":
        raise RuntimeError(f"{agent}: the model declined this request")
    if r.parsed_output is None:
        raise RuntimeError(f"{agent}: no structured answer (stop reason {r.stop_reason})")
    tokens = (r.usage.input_tokens or 0) + (r.usage.output_tokens or 0)
    trace.log(agent, "call", note, ms=round((time.time() - t0) * 1000), tokens=tokens)
    return r.parsed_output
