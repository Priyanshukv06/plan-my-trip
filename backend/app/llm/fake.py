"""In-memory provider for tests and offline development. Never calls a network."""

from collections import deque
from collections.abc import AsyncIterator

from pydantic import BaseModel

from app.llm.base import LLMError, LLMResult, LLMUsage
from app.llm.prompts import Prompt


class StreamFailure:
    """Queue this to make a stream yield `after` characters, then raise `error`."""

    def __init__(self, text: str, after: int, error: LLMError) -> None:
        self.text, self.after, self.error = text, after, error


Response = str | LLMError | StreamFailure


class FakeProvider:
    name = "fake"

    def __init__(
        self, responses: list[Response] | None = None, model: str = "fake-1", chunk_size: int = 7
    ) -> None:
        self.model = model
        self.chunk_size = chunk_size
        self._responses: deque[Response] = deque(responses or [])
        self.prompts: list[Prompt] = []
        self.calls: list[str] = []  # "generate" / "stream", in order

    def queue(self, *responses: Response) -> None:
        self._responses.extend(responses)

    def _next(self, prompt: Prompt, call: str) -> Response:
        self.prompts.append(prompt)
        self.calls.append(call)
        if not self._responses:
            raise AssertionError("FakeProvider has no queued response")
        return self._responses.popleft()

    def _result(self, text: str) -> LLMResult:
        return LLMResult(
            text=text,
            provider=self.name,
            model=self.model,
            latency_ms=1,
            usage=LLMUsage(input_tokens=10, output_tokens=20),
        )

    async def generate_json(self, prompt: Prompt, response_model: type[BaseModel]) -> LLMResult:
        response = self._next(prompt, "generate")
        if isinstance(response, LLMError):
            raise response
        if isinstance(response, StreamFailure):
            raise response.error
        return self._result(response)

    async def stream_json(
        self, prompt: Prompt, response_model: type[BaseModel]
    ) -> AsyncIterator[str | LLMResult]:
        response = self._next(prompt, "stream")
        if isinstance(response, LLMError):
            raise response
        text, limit = (
            (response.text, response.after)
            if isinstance(response, StreamFailure)
            else (response, None)
        )
        sent = text if limit is None else text[:limit]
        for start in range(0, len(sent), self.chunk_size):
            yield sent[start : start + self.chunk_size]
        if isinstance(response, StreamFailure):
            raise response.error
        yield self._result(text)
