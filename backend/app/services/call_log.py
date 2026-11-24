"""Records one `llm_calls` row per itinerary request, without slowing or breaking the request.

Writes run as background tasks: the user's response never waits for the database, and a
database problem only produces a warning in the server log.
"""

import asyncio
import logging
from dataclasses import dataclass

from app.db.database import Database
from app.db.models import LLMCall
from app.db.repository import add_llm_call
from app.llm.base import LLMError, LLMResult
from app.observability import request_id
from app.services.itinerary_service import InvalidLLMResponseError
from app.services.usage import current_ledger

logger = logging.getLogger(__name__)

# Strong references so pending writes aren't garbage-collected before they finish.
_pending: set[asyncio.Task[None]] = set()


@dataclass(frozen=True)
class CallOutcome:
    task: str
    provider: str
    model: str
    prompt_version: str
    status: str  # ok / invalid_output / error / cancelled
    latency_ms: int
    attempts: int = 0
    error_kind: str | None = None
    result: LLMResult | None = None

    @classmethod
    def success(
        cls, task: str, result: LLMResult, prompt_version: str, attempts: int, latency_ms: int
    ) -> "CallOutcome":
        return cls(
            task=task,
            provider=result.provider,
            model=result.model,
            prompt_version=prompt_version,
            status="ok",
            latency_ms=latency_ms,
            attempts=attempts,
            result=result,
        )

    @classmethod
    def failure(
        cls,
        task: str,
        exc: BaseException | None,
        *,
        provider: str,
        model: str,
        prompt_version: str,
        latency_ms: int,
    ) -> "CallOutcome":
        if isinstance(exc, InvalidLLMResponseError):
            status, kind, attempts = "invalid_output", None, exc.attempts
        elif isinstance(exc, LLMError):
            status, kind, attempts = "error", str(exc.kind), 0
        elif exc is None or isinstance(exc, asyncio.CancelledError):
            status, kind, attempts = "cancelled", None, 0
        else:
            status, kind, attempts = "error", type(exc).__name__, 0
        return cls(
            task=task,
            provider=provider,
            model=model,
            prompt_version=prompt_version,
            status=status,
            latency_ms=latency_ms,
            attempts=attempts,
            error_kind=kind,
        )

    def to_row(self) -> LLMCall:
        usage = self.result.usage if self.result else None
        ledger = current_ledger.get()
        if ledger is not None:
            usage = ledger.usage
        return LLMCall(
            task=self.task,
            provider=self.provider,
            model=self.model[:200],
            prompt_version=self.prompt_version,
            status=self.status,
            error_kind=self.error_kind,
            attempts=ledger.attempts if ledger else self.attempts,
            latency_ms=self.latency_ms,
            input_tokens=usage.input_tokens if usage else 0,
            output_tokens=usage.output_tokens if usage else 0,
            thinking_tokens=usage.thinking_tokens if usage else 0,
            request_id=request_id.get() if request_id.get() != "-" else None,
            fallback_count=ledger.fallbacks if ledger else 0,
            usage_complete=(ledger.attempts == ledger.completed)
            if ledger
            else self.result is not None,
        )


async def _write(db: Database, outcome: CallOutcome) -> None:
    try:
        async with db.background_lock:
            await add_llm_call(db, outcome.to_row())
    except Exception:
        logger.warning("could not record LLM call")


def record_call(db: Database | None, outcome: CallOutcome) -> None:
    if db is None:
        return
    if len(_pending) >= 128:
        logger.warning("call log queue full; dropping telemetry")
        return
    task = asyncio.get_running_loop().create_task(_write(db, outcome))
    _pending.add(task)
    task.add_done_callback(_pending.discard)


async def wait_for_pending_writes() -> None:
    """Used at shutdown and in tests."""
    if _pending:
        tasks = list(_pending)
        done, pending = await asyncio.wait(tasks, timeout=5)
        for task in pending:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
