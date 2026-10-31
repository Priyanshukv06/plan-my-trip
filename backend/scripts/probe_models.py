"""Quick latency probe: a tiny prompt per model, to tell "model is slow/overloaded" apart from
"our request is heavy". Run from backend/:  python -m scripts.probe_models [model ...]
"""

import asyncio
import sys
import time

from google import genai

from app.config import get_settings

DEFAULT_MODELS = ["gemini-flash-latest", "gemini-flash-lite-latest"]


async def probe(client: genai.Client, model: str) -> None:
    started = time.perf_counter()
    try:
        async with asyncio.timeout(45):
            response = await client.aio.models.generate_content(
                model=model, contents="Reply with the single word: ok"
            )
        meta = response.usage_metadata
        thinking = (meta.thoughts_token_count or 0) if meta else 0
        print(
            f"{model:<28} {time.perf_counter() - started:5.1f}s  "
            f"text={(response.text or '').strip()!r} thinking_tokens={thinking}"
        )
    except Exception as exc:  # report and keep probing the other models
        print(
            f"{model:<28} {time.perf_counter() - started:5.1f}s  FAILED {type(exc).__name__}: "
            f"{str(exc)[:160]}"
        )


async def main() -> None:
    key = get_settings().gemini_api_key
    assert key is not None, "GEMINI_API_KEY missing"
    client = genai.Client(api_key=key.get_secret_value())
    for model in sys.argv[1:] or DEFAULT_MODELS:
        await probe(client, model)


if __name__ == "__main__":
    asyncio.run(main())
