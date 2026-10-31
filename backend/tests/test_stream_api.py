import json

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_llm_provider
from app.llm.base import LLMError, LLMErrorKind
from app.llm.fake import FakeProvider, StreamFailure
from app.llm.fallback import FallbackProvider
from app.llm.prompts import Prompt
from app.main import create_app
from app.services.itinerary_stream import stream_itinerary
from tests.factories import itinerary_json

URL = "/api/itineraries/stream"
BODY = {"description": "Kyoto"}


def parse_sse(text: str) -> list[tuple[str, dict]]:
    events = []
    for frame in text.replace("\r\n", "\n").split("\n\n"):
        if not frame.strip():
            continue
        lines = dict(line.split(": ", 1) for line in frame.split("\n"))
        events.append((lines["event"], json.loads(lines["data"])))
    return events


@pytest.fixture
def fake() -> FakeProvider:
    return FakeProvider()


@pytest.fixture
def client(fake: FakeProvider) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_llm_provider] = lambda: fake
    return TestClient(app)


def test_streams_days_then_the_final_itinerary(client: TestClient, fake: FakeProvider) -> None:
    fake.queue(itinerary_json())
    response = client.post(URL, json=BODY)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["x-accel-buffering"] == "no"
    events = parse_sse(response.text)
    assert [name for name, _ in events] == ["start", "day", "day", "done"]
    assert [data["id"] for name, data in events if name == "day"] == ["d1", "d2"]
    done = events[-1][1]
    # Previews match the final result exactly.
    assert done["days"] == [data for name, data in events if name == "day"]
    assert done["budget"]["total"] == 45000.56
    assert fake.calls == ["stream"]


def test_error_before_streaming_starts_is_a_real_http_error(
    client: TestClient, fake: FakeProvider
) -> None:
    fake.queue(LLMError(LLMErrorKind.RATE_LIMITED, "quota"))
    response = client.post(URL, json=BODY)
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "rate_limited"


def test_failure_mid_stream_sends_error_event(client: TestClient, fake: FakeProvider) -> None:
    text = itinerary_json()
    first_day_end = text.index('"title": "Arashiyama"')  # second day has started, not finished
    fake.queue(StreamFailure(text, first_day_end, LLMError(LLMErrorKind.UPSTREAM, "reset")))
    events = parse_sse(client.post(URL, json=BODY).text)
    assert [name for name, _ in events] == ["start", "day", "error"]
    assert events[-1][1]["error"]["code"] == "upstream_error"
    assert "reset" not in json.dumps(events)


def test_invalid_answer_triggers_retry_event_then_success(
    client: TestClient, fake: FakeProvider
) -> None:
    fake.queue(itinerary_json(days=[{"title": "x", "summary": "y", "stops": [{"title": "t"}]}]))
    fake.queue(itinerary_json())
    events = parse_sse(client.post(URL, json=BODY).text)
    names = [name for name, _ in events]
    assert names[0] == "start"
    assert names.count("retry") == 1
    assert names[-1] == "done"
    assert fake.calls == ["stream", "stream"]


def test_invalid_twice_ends_with_invalid_response(client: TestClient, fake: FakeProvider) -> None:
    fake.queue('{"days": []}', '{"days": []}')
    events = parse_sse(client.post(URL, json=BODY).text)
    assert events[-1] == (
        "error",
        {
            "error": {
                "code": "invalid_response",
                "message": "The AI's answer wasn't a usable itinerary. Try again.",
            }
        },
    )


def test_bad_request_is_rejected_before_any_llm_call(
    client: TestClient, fake: FakeProvider
) -> None:
    response = client.post(URL, json={"description": ""})
    assert response.status_code == 422
    assert fake.calls == []


PROMPT = Prompt(system="s", user="u")


async def collect(events) -> list:
    return [event async for event in events]


async def test_fallback_switches_model_only_before_first_fragment() -> None:
    main = FakeProvider([LLMError(LLMErrorKind.UPSTREAM, "overloaded")], model="big")
    backup = FakeProvider([itinerary_json()], model="small")
    events = await collect(stream_itinerary(FallbackProvider([main, backup]), PROMPT))
    assert events[-1].kind == "done"


async def test_no_fallback_once_text_was_sent() -> None:
    failure = StreamFailure(itinerary_json(), 50, LLMError(LLMErrorKind.UPSTREAM, "cut"))
    main = FakeProvider([failure], model="big")
    backup = FakeProvider([itinerary_json()], model="small")
    events = await collect(stream_itinerary(FallbackProvider([main, backup]), PROMPT))
    assert events[-1].kind == "error"
    assert backup.calls == []


async def test_client_disconnect_stops_the_stream() -> None:
    checks = 0

    async def disconnected() -> bool:
        nonlocal checks
        checks += 1
        return checks > 3

    provider = FakeProvider([itinerary_json()], chunk_size=5)
    events = await collect(stream_itinerary(provider, PROMPT, is_disconnected=disconnected))
    assert all(event.kind not in ("done", "error") for event in events)


async def test_budget_exceeded_becomes_timeout_error() -> None:
    events = await collect(stream_itinerary(FakeProvider([itinerary_json()]), PROMPT, budget=-1))
    assert events[-1].kind == "error"
    assert isinstance(events[-1].data, LLMError)
    assert events[-1].data.kind == LLMErrorKind.TIMEOUT
