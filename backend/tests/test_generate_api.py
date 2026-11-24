import json

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.api.deps import get_llm_provider
from app.config import Settings, get_settings
from app.llm.base import LLMError, LLMErrorKind
from app.llm.fake import FakeProvider
from app.main import create_app
from tests.factories import day_payload, itinerary_json

URL = "/api/itineraries/generate"


@pytest.fixture
def fake() -> FakeProvider:
    return FakeProvider()


@pytest.fixture
def client(fake: FakeProvider) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_llm_provider] = lambda: fake
    return TestClient(app)


def test_generate_success(client: TestClient, fake: FakeProvider) -> None:
    fake.queue(itinerary_json(days=[day_payload() for _ in range(3)]))
    response = client.post(URL, json={"description": "3 days in Kyoto", "preferences": {"days": 3}})

    assert response.status_code == 200
    body = response.json()
    assert body["destination"] == "Kyoto, Japan"
    assert body["days"][0]["stops"][0]["id"] == "d1-s1"
    assert body["budget"]["total"] == 45000.56
    assert "Trip length: exactly 3 days" in fake.prompts[0].user


def test_invalid_output_is_retried_once(client: TestClient, fake: FakeProvider) -> None:
    fake.queue('{"title": "cut off', itinerary_json())
    response = client.post(URL, json={"description": "Kyoto"})
    assert response.status_code == 200
    assert len(fake.prompts) == 2


def test_invalid_output_twice_is_502(client: TestClient, fake: FakeProvider) -> None:
    fake.queue("nope", json.dumps({"days": []}))
    response = client.post(URL, json={"description": "Kyoto"})
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "invalid_response"
    assert "nope" not in response.text  # raw LLM output never reaches the client


@pytest.mark.parametrize(
    ("kind", "status", "code"),
    [
        (LLMErrorKind.RATE_LIMITED, 429, "rate_limited"),
        (LLMErrorKind.TIMEOUT, 504, "upstream_timeout"),
        (LLMErrorKind.UPSTREAM, 502, "upstream_error"),
        (LLMErrorKind.BAD_REQUEST, 502, "upstream_error"),
        (LLMErrorKind.AUTH, 503, "llm_not_configured"),
    ],
)
def test_llm_errors_are_mapped_and_not_retried(
    client: TestClient, fake: FakeProvider, kind: LLMErrorKind, status: int, code: str
) -> None:
    fake.queue(LLMError(kind, "secret provider detail"))
    response = client.post(URL, json={"description": "Kyoto"})
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert "secret provider detail" not in response.text
    assert len(fake.prompts) == 1


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({}, "description"),
        ({"description": "   "}, "description"),
        ({"description": "Kyoto", "preferences": {"days": 99}}, "preferences.days"),
    ],
)
def test_bad_requests_get_field_errors(client: TestClient, body: dict, field: str) -> None:
    response = client.post(URL, json=body)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "invalid_request"
    assert error["fields"][0]["path"] == field


def test_missing_api_key_is_503() -> None:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, gemini_api_key=None)
    response = TestClient(app).post(URL, json={"description": "Kyoto"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "llm_not_configured"


def test_configured_key_builds_gemini_provider() -> None:
    from app.llm.factory import build_provider

    settings = Settings(
        _env_file=None, gemini_api_key=SecretStr("k"), gemini_model="m", gemini_fallback_models=""
    )
    provider = build_provider(settings)
    assert (provider.name, provider.model) == ("gemini", "m")


def test_unknown_provider_is_not_configured() -> None:
    from app.llm.factory import build_provider

    with pytest.raises(LLMError) as info:
        build_provider(Settings(_env_file=None, llm_provider="nope"))
    assert info.value.kind == LLMErrorKind.NOT_CONFIGURED
