from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_llm_provider
from app.config import Settings, get_settings
from app.limits import DailyCap, Limits, RateLimitExceededError, SlidingWindowLimiter
from app.llm.fake import FakeProvider
from app.main import create_app
from tests.factories import itinerary_json


def test_sliding_window_allows_limit_then_blocks_until_window_passes() -> None:
    now = [0.0]
    limiter = SlidingWindowLimiter(2, 60, clock=lambda: now[0])
    assert limiter.check("a") is None
    assert limiter.check("a") is None
    assert limiter.check("a") == pytest.approx(60)
    assert limiter.check("b") is None  # other clients are independent
    now[0] = 60.5
    assert limiter.check("a") is None


def test_zero_disables_a_limit() -> None:
    limiter = SlidingWindowLimiter(0, 60)
    assert all(limiter.check("a") is None for _ in range(100))


def test_daily_cap_resets_at_the_next_day() -> None:
    day = [date(2026, 11, 1)]
    cap = DailyCap(2, today=lambda: day[0])
    assert cap.check() is None and cap.check() is None
    assert cap.check() is not None
    day[0] = date(2026, 11, 2)
    assert cap.check() is None


def test_per_client_rejections_do_not_use_up_the_global_cap() -> None:
    limits = Limits(
        Settings(
            _env_file=None, rate_limit_llm_per_minute=1, llm_daily_cap=3, rate_limit_llm_per_day=0
        )
    )
    limits.check_llm("a")
    for _ in range(5):
        with pytest.raises(RateLimitExceededError):
            limits.check_llm("a")
    limits.check_llm("b")
    limits.check_llm("c")
    with pytest.raises(RateLimitExceededError) as info:
        limits.check_llm("d")
    assert info.value.scope == "daily_cap"


def client_with(settings: Settings, fake: FakeProvider) -> TestClient:
    app = create_app(settings)
    app.dependency_overrides[get_llm_provider] = lambda: fake
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app)


def test_llm_endpoints_return_429_with_retry_after() -> None:
    fake = FakeProvider()
    fake.queue(itinerary_json(), itinerary_json())
    client = client_with(Settings(_env_file=None, rate_limit_llm_per_minute=2), fake)
    for _ in range(2):
        assert (
            client.post("/api/itineraries/generate", json={"description": "x"}).status_code == 200
        )
    blocked = client.post("/api/itineraries/stream", json={"description": "x"})
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "too_many_requests"
    assert int(blocked.headers["retry-after"]) > 0
    assert len(fake.prompts) == 2  # the blocked request never reached the LLM


def test_health_is_never_limited() -> None:
    client = client_with(Settings(_env_file=None, rate_limit_other_per_minute=1), FakeProvider())
    assert all(client.get("/api/health").status_code == 200 for _ in range(5))


def test_oversized_bodies_are_rejected_before_parsing() -> None:
    client = client_with(Settings(_env_file=None, max_request_bytes=1000), FakeProvider())
    response = client.post("/api/itineraries/generate", json={"description": "x" * 5000})
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "request_too_large"
