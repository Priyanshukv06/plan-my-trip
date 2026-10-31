from scripts.export_openapi import OUTPUT, render_spec


def test_committed_openapi_spec_is_current() -> None:
    assert OUTPUT.exists(), "run: python -m scripts.export_openapi"
    assert OUTPUT.read_text(encoding="utf-8") == render_spec(), (
        "frontend/openapi.json is stale. Run `python -m scripts.export_openapi` in backend/, "
        "then `npm run gen:api` in frontend/."
    )
