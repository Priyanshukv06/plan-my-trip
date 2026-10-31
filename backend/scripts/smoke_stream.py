"""Live streaming smoke test against a RUNNING server (checks real HTTP + SSE, no buffering).

Start the API first (uvicorn app.main:app), then from backend/:
    python -m scripts.smoke_stream [base_url] ["trip description"]
Prints each event with the time it arrived, so you can see days arriving one by one.
"""

import json
import sys
import time

import httpx2 as httpx


def main() -> int:
    base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
    description = sys.argv[2] if len(sys.argv) > 2 else "4 days in Rome, history and great food"
    body = {"description": description, "preferences": {"days": 4, "pace": "balanced"}}
    started = time.perf_counter()
    event = ""
    final = None
    with httpx.Client(timeout=180) as client:
        with client.stream("POST", f"{base}/api/itineraries/stream", json=body) as response:
            print(
                f"{time.perf_counter() - started:6.1f}s  HTTP {response.status_code} "
                f"{response.headers.get('content-type')}"
            )
            if response.status_code != 200:
                print(response.read().decode())
                return 1
            for line in response.iter_lines():
                if line.startswith("event:"):
                    event = line.split(":", 1)[1].strip()
                elif line.startswith("data:"):
                    data = json.loads(line.split(":", 1)[1])
                    elapsed = time.perf_counter() - started
                    if event == "day":
                        print(
                            f"{elapsed:6.1f}s  day {data['day_number']}: {data['title']} "
                            f"({len(data['stops'])} stops)"
                        )
                    elif event == "done":
                        final = data
                        print(f"{elapsed:6.1f}s  done: {data['title']} | {len(data['days'])} days")
                    else:
                        print(f"{elapsed:6.1f}s  {event}: {json.dumps(data)[:200]}")
        if not final:
            return 1
        # Save and reopen through the API (needs DATABASE_URL on the server).
        saved = client.post(f"{base}/api/trips", json={"itinerary": final, "request": body})
        if saved.status_code != 201:
            print(f"save: HTTP {saved.status_code} {saved.text[:200]}")
            return 1
        slug = saved.json()["slug"]
        loaded = client.get(f"{base}/api/trips/{slug}")
        same = loaded.status_code == 200 and loaded.json()["itinerary"] == final
        print(f"saved as /api/trips/{slug} -> reopened: {'identical' if same else 'MISMATCH'}")
        return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
