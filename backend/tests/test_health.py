from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import Settings, get_settings
from app.main import create_app


def make_client(settings: Settings) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app)


def test_health_reports_ok_without_key() -> None:
    client = make_client(Settings(_env_file=None, gemini_api_key=None))
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "llm_provider": "gemini",
        "llm_configured": False,
        "storage_configured": False,
    }


def test_health_reports_configured_but_never_leaks_key() -> None:
    client = make_client(Settings(_env_file=None, gemini_api_key=SecretStr("secret-test-key")))
    response = client.get("/api/health")
    assert response.json()["llm_configured"] is True
    assert "secret-test-key" not in response.text
