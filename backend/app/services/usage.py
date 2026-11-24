"""Reserve durable daily capacity before each model attempt; fail closed on DB failure.

Token reservations are conservative UTF-8 input bytes plus the maximum output allowance.
Reservations are never refunded, including unknown usage after cancellation or timeout.
They are a workload ceiling, not a claim about the provider's monetary bill.
"""

import json
from contextlib import aclosing
from contextvars import ContextVar
from datetime import UTC, datetime, timedelta
from math import ceil

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.db.models import UsageDay
from app.limits import DailyCap, RateLimitExceededError
from app.llm.base import LLMResult, LLMUsage
from app.llm.fallback import FallbackProvider

current_ledger: ContextVar["AttemptLedger | None"] = ContextVar("attempt_ledger", default=None)


class Capacity:
    def __init__(self, settings):
        self.settings = settings
        self.active = 0
        self.cap = DailyCap(settings.llm_daily_cap)
        self.day = datetime.now(UTC).date()
        self.tokens = 0

    async def reserve(self, db, prompt, response_model=None):
        tokens = (
            len((prompt.system + prompt.user).encode("utf-8")) + self.settings.llm_max_output_tokens
        )
        if response_model is not None:
            tokens += len(json.dumps(response_model.model_json_schema()).encode("utf-8")) + 1024
        now = datetime.now(UTC)
        day = now.date()
        reset = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        retry_after = max(1, ceil((reset - now).total_seconds()))
        if db is None:
            if self.settings.environment == "production":
                from app.api.deps import DatabaseUnavailableError

                raise DatabaseUnavailableError
            if day != self.day:
                self.day, self.tokens = day, 0
            if (
                self.settings.llm_daily_token_budget
                and self.tokens + tokens > self.settings.llm_daily_token_budget
            ):
                raise RateLimitExceededError(retry_after, "daily_cap")
            retry = self.cap.check()
            if retry is not None:
                raise RateLimitExceededError(round(retry), "daily_cap")
            self.tokens += tokens
            return
        insert = pg_insert if db.engine.dialect.name == "postgresql" else sqlite_insert
        statement = insert(UsageDay).values(day=day, attempts=1, reserved_tokens=tokens)
        criteria = []
        if self.settings.llm_daily_cap:
            criteria.append(UsageDay.attempts < self.settings.llm_daily_cap)
        if self.settings.llm_daily_token_budget:
            if tokens > self.settings.llm_daily_token_budget:
                raise RateLimitExceededError(retry_after, "daily_cap")
            criteria.append(
                UsageDay.reserved_tokens + tokens <= self.settings.llm_daily_token_budget
            )
        from sqlalchemy import and_, true

        statement = statement.on_conflict_do_update(
            index_elements=[UsageDay.day],
            set_={
                "attempts": UsageDay.attempts + 1,
                "reserved_tokens": UsageDay.reserved_tokens + tokens,
            },
            where=and_(*criteria) if criteria else true(),
        ).returning(UsageDay.attempts)
        async with db.session() as session:
            count = await session.scalar(statement)
            await session.commit()
        if count is None:
            raise RateLimitExceededError(retry_after, "daily_cap")


class AttemptLedger:
    def __init__(self, capacity, db):
        self.capacity, self.db = capacity, db
        self.attempts = 0
        self.fallbacks = 0
        self.completed = 0
        self.usage = LLMUsage()

    def add(self, result):
        self.completed += int(result.usage_known)
        self.usage = LLMUsage(
            self.usage.input_tokens + result.usage.input_tokens,
            self.usage.output_tokens + result.usage.output_tokens,
            self.usage.thinking_tokens + result.usage.thinking_tokens,
        )

    def wrap(self, provider):
        if isinstance(provider, FallbackProvider):
            return FallbackProvider([self.wrap(p) for p in provider._providers])
        return MeteredProvider(provider, self)


class MeteredProvider:
    def __init__(self, inner, ledger):
        self.inner, self.ledger = inner, ledger
        self.name, self.model = inner.name, inner.model

    async def generate_json(self, prompt, response_model):
        await self.ledger.capacity.reserve(self.ledger.db, prompt, response_model)
        self.ledger.attempts += 1
        result = await self.inner.generate_json(prompt, response_model)
        self.ledger.add(result)
        return result

    async def stream_json(self, prompt, response_model):
        await self.ledger.capacity.reserve(self.ledger.db, prompt, response_model)
        self.ledger.attempts += 1
        async with aclosing(self.inner.stream_json(prompt, response_model)) as stream:
            async for item in stream:
                if isinstance(item, LLMResult):
                    self.ledger.add(item)
                yield item
