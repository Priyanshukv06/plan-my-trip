"""Write the API's OpenAPI spec to frontend/openapi.json (the frontend generates its types from it).

Run from backend/ after changing any request/response model:  python -m scripts.export_openapi
A test fails if the committed file is stale.
"""

import json
from pathlib import Path

from app.main import create_app

OUTPUT = Path(__file__).resolve().parents[2] / "frontend" / "openapi.json"


def render_spec() -> str:
    return json.dumps(create_app().openapi(), indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    OUTPUT.write_text(render_spec(), encoding="utf-8", newline="\n")
    print(f"wrote {OUTPUT}")
