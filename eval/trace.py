"""Per-run traces for the eval: every LLM call (tokens, cost, latency) and every fixer round.

install() wraps two functions for the whole eval process, without touching the agents' code:
  - litellm.acompletion: the only way the agents reach the model (agents/llm.py)
  - agents.fixer.run_round: one call per fixer round, returns the round's Attempt
Each run sets its own Trace in a ContextVar, so runs executing in parallel don't mix.
"""

import time
from contextvars import ContextVar
from dataclasses import dataclass, field

import litellm

from agents import fixer


@dataclass
class LLMCall:
    schema: str  # DeviceReport (analyze) or FixPlan (fix)
    ok: bool
    seconds: float
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0


@dataclass
class Trace:
    llm: list[LLMCall] = field(default_factory=list)
    rounds: list[str] = field(default_factory=list)  # outcome of each fixer round

    @property
    def cost_usd(self) -> float:
        return sum(c.cost_usd for c in self.llm)


current: ContextVar[Trace | None] = ContextVar("eval_trace", default=None)


def round_outcome(attempt) -> str:
    """passed | fails | code_error | harm | llm_error, from a fixer Attempt."""
    if attempt.error:
        if attempt.error.startswith("generator failed"):
            return "llm_error"
        if attempt.error.startswith("do-no-harm"):
            return "harm"
        return "code_error"
    return "fails" if attempt.failing else "passed"


def _cost(response) -> float:
    try:
        return float(litellm.completion_cost(completion_response=response) or 0.0)
    except Exception:  # noqa: BLE001 -- unknown model price: tokens are still recorded
        return 0.0


_installed = False


def install() -> None:
    global _installed
    if _installed:
        return
    _installed = True

    real_completion = litellm.acompletion
    real_round = fixer.run_round

    async def traced_completion(*args, **kwargs):
        trace = current.get()
        schema = getattr(kwargs.get("response_format"), "__name__", "?")
        t0 = time.perf_counter()
        try:
            response = await real_completion(*args, **kwargs)
        except Exception:
            if trace is not None:
                trace.llm.append(LLMCall(schema, ok=False, seconds=time.perf_counter() - t0))
            raise
        if trace is not None:
            usage = getattr(response, "usage", None)
            trace.llm.append(
                LLMCall(
                    schema,
                    ok=True,
                    seconds=time.perf_counter() - t0,
                    tokens_in=getattr(usage, "prompt_tokens", 0) or 0,
                    tokens_out=getattr(usage, "completion_tokens", 0) or 0,
                    cost_usd=_cost(response),
                )
            )
        return response

    async def traced_round(*args, **kwargs):
        attempt = await real_round(*args, **kwargs)
        if (trace := current.get()) is not None:
            trace.rounds.append(round_outcome(attempt))
        return attempt

    litellm.acompletion = traced_completion
    fixer.run_round = traced_round
