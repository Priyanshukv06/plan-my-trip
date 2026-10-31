"""In-memory provider for tests and offline development. Never calls a network."""

from collections import deque

from pydantic import BaseModel

from app.llm.base import LLMError, LLMResult, LLMUsage
from app.llm.prompts import Prompt


class FakeProvider:
    name = "fake"

    def __init__(
        self, responses: list[str | LLMError] | None = None, model: str = "fake-1"
    ) -> None:
        self.model = model
        self._responses: deque[str | LLMError] = deque(responses or [])
        self.prompts: list[Prompt] = []

    def queue(self, *responses: str | LLMError) -> None:
        self._responses.extend(responses)

    async def generate_json(self, prompt: Prompt, response_model: type[BaseModel]) -> LLMResult:
        self.prompts.append(prompt)
        if not self._responses:
            raise AssertionError("FakeProvider has no queued response")
        response = self._responses.popleft()
        if isinstance(response, LLMError):
            raise response
        return LLMResult(
            text=response,
            provider=self.name,
            model=self.model,
            latency_ms=1,
            usage=LLMUsage(input_tokens=10, output_tokens=20),
        )
