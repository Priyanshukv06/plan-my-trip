"""Summary of the LLM call log: reliability, speed and size per task, model and status.

Run from backend/:  python -m scripts.llm_stats [days=7]
"""

import asyncio
import sys
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.config import get_settings
from app.db.database import Database
from app.db.models import LLMCall


async def main() -> int:
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 7
    url = get_settings().database_url
    if url is None:
        print("DATABASE_URL is not set")
        return 1
    db = Database(url.get_secret_value())
    since = datetime.now(UTC) - timedelta(days=days)
    query = (
        select(
            LLMCall.task,
            LLMCall.model,
            LLMCall.status,
            func.coalesce(LLMCall.error_kind, ""),
            func.count(),
            func.avg(LLMCall.latency_ms),
            func.avg(LLMCall.output_tokens),
            func.avg(LLMCall.attempts),
        )
        .where(LLMCall.created_at >= since)
        .group_by(LLMCall.task, LLMCall.model, LLMCall.status, LLMCall.error_kind)
        .order_by(LLMCall.task, func.count().desc())
    )
    try:
        async with db.session() as session:
            rows = (await session.execute(query)).all()
    finally:
        await db.dispose()

    print(f"LLM calls in the last {days} day(s)\n")
    header = f"{'task':<9}{'model':<30}{'status':<15}{'error':<14}{'n':>4}{'avg ms':>9}"
    print(header + f"{'avg out tok':>13}{'avg tries':>11}")
    for task, model, status, error, n, ms, out_tokens, attempts in rows:
        print(
            f"{task:<9}{model[:29]:<30}{status:<15}{error:<14}{n:>4}{ms or 0:>9.0f}"
            f"{out_tokens or 0:>13.0f}{attempts or 0:>11.1f}"
        )
    if not rows:
        print("(no calls yet)")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
