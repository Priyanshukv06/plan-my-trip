import json

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_llm_provider
from app.llm.base import LLMError, LLMErrorKind
from app.llm.fake import FakeProvider
from app.main import create_app
from app.schemas.itinerary import parse_llm_itinerary
from tests.factories import day_payload, itinerary_json, stop_payload

URL = "/api/itineraries/refine"


@pytest.fixture
def fake() -> FakeProvider:
    return FakeProvider()


@pytest.fixture
def client(fake: FakeProvider) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_llm_provider] = lambda: fake
    return TestClient(app)


def current_itinerary() -> dict:
    return parse_llm_itinerary(itinerary_json()).model_dump()


def test_refine_returns_updated_itinerary(client: TestClient, fake: FakeProvider) -> None:
    updated = itinerary_json(days=[day_payload(stops=[stop_payload(title="Tea ceremony")])])
    fake.queue(updated)
    response = client.post(
        URL,
        json={
            "itinerary": current_itinerary(),
            "instruction": "Relax!",
            "allow_day_count_change": True,
        },
    )

    assert response.status_code == 200
    assert response.json()["days"][0]["stops"][0]["title"] == "Tea ceremony"
    assert response.json()["days"][0]["stops"][0]["id"] != "d1-s1"
    assert "<change_request>\nRelax!\n</change_request>" in fake.prompts[0].user


def test_refine_sends_the_users_edited_itinerary(client: TestClient, fake: FakeProvider) -> None:
    edited = current_itinerary()
    edited["days"][0]["stops"] = edited["days"][0]["stops"][1:]  # user removed the first stop
    fake.queue(itinerary_json())
    client.post(URL, json={"itinerary": edited, "instruction": "add a market"})

    sent = fake.prompts[0].user
    payload = json.loads(sent.split("<current_itinerary>\n")[1].split("\n</current_itinerary>")[0])
    assert [s["title"] for s in payload["days"][0]["stops"]] == ["Nishiki"]


def test_invalid_answer_is_retried_then_502(client: TestClient, fake: FakeProvider) -> None:
    fake.queue("garbage", "more garbage")
    response = client.post(URL, json={"itinerary": current_itinerary(), "instruction": "x"})
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "invalid_response"
    assert len(fake.prompts) == 2


def test_llm_error_is_mapped(client: TestClient, fake: FakeProvider) -> None:
    fake.queue(LLMError(LLMErrorKind.RATE_LIMITED, "quota"))
    response = client.post(URL, json={"itinerary": current_itinerary(), "instruction": "x"})
    assert response.status_code == 429


@pytest.mark.parametrize(
    ("mutate", "field"),
    [
        (lambda body: body.update(instruction="   "), "instruction"),
        (lambda body: body.update(instruction="x" * 1001), "instruction"),
        (lambda body: body["itinerary"]["days"][0].update(stops=[]), "itinerary.days.0.stops"),
        (lambda body: body["itinerary"].update(days=[]), "itinerary.days"),
        (lambda body: body.update(extra=1), "extra"),
    ],
)
def test_bad_refine_requests_are_rejected_before_the_llm(
    client: TestClient, fake: FakeProvider, mutate, field: str
) -> None:
    body = {"itinerary": current_itinerary(), "instruction": "make it relaxed"}
    mutate(body)
    response = client.post(URL, json=body)
    assert response.status_code == 422
    assert response.json()["error"]["fields"][0]["path"] == field
    assert fake.prompts == []
