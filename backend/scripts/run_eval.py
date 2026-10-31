"""Evaluation harness: runs fixed trip requests through the REAL pipeline and scores the output.

Run from backend/:
  python -m scripts.run_eval                          # main model from .env, plan checks only
  python -m scripts.run_eval --model gemini-flash-latest --limit 5
  python -m scripts.run_eval --geo --refine           # + map/geography + refine checks (slower)

Each run writes evals/reports/<time>_<model>_<prompt>.json and prints a summary. Compare
reports to judge a model or prompt change with numbers instead of impressions.
The model is called WITHOUT fallback, so the scores belong to exactly that model.
"""

import argparse
import asyncio
import json
import logging
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean, median

from pydantic import SecretStr

from app.config import get_settings
from app.db.database import Database
from app.geo.factory import build_geocoder
from app.llm.base import LLMError
from app.llm.factory import build_provider
from app.llm.prompts import PROMPT_VERSION
from app.schemas.trip_request import TripRequest
from app.services.itinerary_service import (
    InvalidLLMResponseError,
    generate_itinerary,
    refine_itinerary,
)
from app.services.locate import locate_itinerary
from evals.metrics import refine_kept_share, score_geography, score_plan

ROOT = Path(__file__).resolve().parents[1] / "evals"
REFINE_INSTRUCTION = "Make day 1 more relaxed with fewer stops."


async def locate_into(geocoder, itinerary) -> None:
    stops = {s.id: s for d in itinerary.days for s in d.stops}
    async for event in locate_itinerary(geocoder, itinerary):
        if event.kind == "point" and event.point and event.stop_id in stops:
            stops[event.stop_id].lat, stops[event.stop_id].lng = event.point.lat, event.point.lng


CASE_TIMEOUT_SECONDS = 300


async def run_case(case: dict, provider, geocoder, refine: bool, sem: asyncio.Semaphore) -> dict:
    async with sem:
        try:
            async with asyncio.timeout(CASE_TIMEOUT_SECONDS):
                return await _run_case(case, provider, geocoder, refine)
        except TimeoutError:
            print(f"  FAIL {case['id']}: case timed out", flush=True)
            return {"id": case["id"], "ok": False, "error": "CaseTimeout"}


async def _run_case(case: dict, provider, geocoder, refine: bool) -> dict:
    request = TripRequest(description=case["description"], preferences=case["preferences"])
    started = time.perf_counter()
    result: dict[str, object] = {"id": case["id"]}
    try:
        outcome = await generate_itinerary(provider, request)
    except (LLMError, InvalidLLMResponseError) as exc:
        result |= {"ok": False, "error": type(exc).__name__, "detail": str(exc)[:200]}
        print(f"  FAIL {case['id']}: {type(exc).__name__}", flush=True)
        return result
    itinerary, llm = outcome.itinerary, outcome.last_result
    result |= {
        "ok": True,
        "attempts": outcome.attempts,
        "latency_ms": round((time.perf_counter() - started) * 1000),
        "input_tokens": llm.usage.input_tokens,
        "output_tokens": llm.usage.output_tokens,
        **score_plan(request, itinerary),
    }
    if geocoder is not None:
        await locate_into(geocoder, itinerary)
        result |= score_geography(itinerary)
    if refine and len(itinerary.days) >= 2:
        try:
            after = (await refine_itinerary(provider, itinerary, REFINE_INSTRUCTION)).itinerary
            result["refine_kept_share"] = refine_kept_share(itinerary, after, changed_day=1)
            result["refine_day1_stops"] = [len(itinerary.days[0].stops), len(after.days[0].stops)]
        except (LLMError, InvalidLLMResponseError) as exc:
            result["refine_error"] = type(exc).__name__
    print(f"  ok   {case['id']} ({result['latency_ms']} ms)", flush=True)
    return result


def summarize(results: list[dict]) -> dict[str, object]:
    ok = [r for r in results if r.get("ok")]

    def avg(key: str) -> float | None:
        values = [r[key] for r in ok if isinstance(r.get(key), int | float) and r[key] is not None]
        return round(mean(values), 3) if values else None

    with_days = [r for r in ok if r.get("days_match") is not None]
    latencies = [r["latency_ms"] for r in ok]
    return {
        "cases": len(results),
        "valid_share": round(len(ok) / len(results), 3) if results else 0.0,
        "first_try_share": round(sum(r["attempts"] == 1 for r in ok) / len(results), 3)
        if results
        else 0.0,
        "days_match_share": round(mean(r["days_match"] for r in with_days), 3)
        if with_days
        else None,
        "pace_ok_share": avg("pace_ok_share"),
        "budget_share": avg("has_budget"),
        "median_latency_ms": median(latencies) if latencies else None,
        "avg_output_tokens": avg("output_tokens"),
        "located_share": avg("located_share"),
        "avg_day_km": avg("avg_day_km"),
        "long_leg_days_per_trip": avg("long_leg_days"),
        "refine_kept_share": avg("refine_kept_share"),
    }


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--model", help="model to evaluate (default: GEMINI_MODEL)")
    parser.add_argument("--limit", type=int, help="only the first N cases")
    parser.add_argument("--only", help="comma-separated case ids to run")
    parser.add_argument("--geo", action="store_true", help="geocode stops and score geography")
    parser.add_argument("--refine", action="store_true", help="also test one refinement per case")
    parser.add_argument("--concurrency", type=int, default=2)
    args = parser.parse_args()

    base = get_settings()
    settings = base.model_copy(
        update={"gemini_model": args.model or base.gemini_model, "gemini_fallback_models": ""}
    )
    if settings.gemini_api_key is None:
        settings = settings.model_copy(update={"gemini_api_key": SecretStr("")})
    provider = build_provider(settings)
    db = Database(base.database_url.get_secret_value()) if args.geo and base.database_url else None
    geocoder = build_geocoder(settings, db) if args.geo else None

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    cases = json.loads((ROOT / "cases.json").read_text(encoding="utf-8"))
    if args.only:
        wanted = {c.strip() for c in args.only.split(",")}
        cases = [c for c in cases if c["id"] in wanted]
    cases = cases[: args.limit]
    print(f"evaluating {provider.model} on {len(cases)} cases (prompt {PROMPT_VERSION})")
    sem = asyncio.Semaphore(max(1, args.concurrency))
    try:
        results = await asyncio.gather(
            *(run_case(c, provider, geocoder, args.refine, sem) for c in cases)
        )
    finally:
        if geocoder is not None:
            await geocoder.aclose()
        if db is not None:
            await db.dispose()

    summary = summarize(list(results))
    report = {
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "model": provider.model,
        "prompt_version": PROMPT_VERSION,
        "options": {"geo": args.geo, "refine": args.refine},
        "summary": summary,
        "results": results,
    }
    out_dir = ROOT / "reports"
    out_dir.mkdir(exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    path = out_dir / f"{stamp}_{provider.model}_{PROMPT_VERSION}.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("\nsummary")
    for key, value in summary.items():
        print(f"  {key:<24} {value}")
    print(f"\nreport: {path.relative_to(ROOT.parent)}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
