# Plan My Trip

**[Try the live demo →](https://plan.priyanshukv.online/)**

Describe a trip in plain words and watch an AI write a timed, day-by-day itinerary. Every stop lands on a 3D map you can fly through, famous sights come with real photos, and the plan is checked against the weather forecast.

![Landing page: headline, trip form and a 3D globe](docs/screenshots/landing-light.jpg)

| The plan, with the destination's best-known sight | The map follows the day you're reading |
|---|---|
| ![Trip banner with the City Palace, Udaipur, and the 3D map](docs/screenshots/plan.jpg) | ![Day 1 with photo cards and the map zoomed to that day](docs/screenshots/plan-day.jpg) |
| **Fly-through tour, with terrain and 3D buildings** | **The plan arrives first; the map fills in as stops are found** |
| ![Fly-through tour captioning a stop](docs/screenshots/tour.jpg) | ![The finished plan while the map is still placing its stops](docs/screenshots/streaming.jpg) |
| **Pick a postcard to start** | **Budget, packing list and tips** |
| ![Postcards with landmark photos](docs/screenshots/postcards.jpg) | ![Budget donut, packing progress and tips](docs/screenshots/notes.jpg) |

<p>
  <img src="docs/screenshots/landing-dark.jpg" width="49%" alt="Landing page in dark mode">
  <img src="docs/screenshots/plan-dark.jpg" width="49%" alt="Plan in dark mode with a navy night map">
</p>
<p>
  <img src="docs/screenshots/mobile-landing.jpg" width="24%" alt="Landing on a phone">
  <img src="docs/screenshots/mobile-plan.jpg" width="24%" alt="A shared plan on a phone">
  <img src="docs/screenshots/globe-dive.jpg" width="49%" alt="The globe after diving to Udaipur">
</p>

## What it does

- **Streams the plan.** The answer arrives over Server-Sent Events. A single-pass scanner pulls each finished day out of the half-written JSON, so day 1 shows up while the AI is still writing day 3.
- **One schema, no drift.** The same Pydantic model is the JSON Schema sent to Gemini and the validator for its reply. The server then cleans up ids, totals and limits, and retries once if the output is invalid.
- **3D map for anywhere on Earth.** MapLibre GL draws OpenFreeMap vector tiles with Terrarium elevation tiles and extruded buildings, all keyless and streamed on demand. The camera follows the day you're scrolling through, the routes draw themselves, and a fly-through tour visits each stop facing the direction of travel.
- **Finds the stops.** The server geocodes each stop inside the destination's area with OpenStreetMap Nominatim. When that finds nothing specific it falls back to Photon, which matches names more loosely. Results are rate limited and cached in Postgres. In the latest evaluation, 96.4% of stops landed on the map.
- **Landmark photos.** Freely licensed lead images from Wikipedia and Wikimedia Commons, with author and licence shown on each one. Generic stops such as "lunch at a local café" get no photo rather than a wrong one.
- **Weather-aware.** With a start date, each day gets an Open-Meteo forecast (or last year's weather for far-off dates). When rain hits a day with outdoor stops, one click asks the AI to re-plan around it.
- **Edit and refine.** Drag stops into a new order, rewrite a single day, or ask for changes in plain words. The AI edits the plan you actually see, including your own changes.
- **Share links.** Save a plan and get an unguessable link. A private token kept in your browser can turn the link off or delete the trip, so no accounts are needed.
- **Built to fail gracefully.** A fallback model takes over when the main one is overloaded, slow or rate limited. The WebGL map loads lazily, with a message if WebGL is unavailable. Every animation respects the OS "reduce motion" setting, and the header lets you switch between light and dark mode.
- **Measured, not guessed.** An evaluation harness runs 20 fixed trips through the real pipeline and scores validity, day count, pace, map coverage, kilometres per day and refine stability, so model and prompt changes are compared with numbers.

## Evaluation (gemini-flash-lite-latest, 20 trips)

| Metric | Result |
|---|---|
| Valid plans | 19/20 (the miss was a 503 from Gemini, not a bad answer) |
| Right number of days / pace respected / budget present | 100% / 100% / 100% |
| Stops placed on the map | 96.4% (78.5% before the Photon fallback) |
| Untouched stops kept by a refine | 100% |
| Median time to a full plan | 5.2 s |

Reports are in [`backend/evals/reports/`](backend/evals/reports). `gemini-flash-latest` failed every case on the same day (503 overloaded, 429 quota), which is why lite is the default and flash is the fallback.

## Architecture

```mermaid
flowchart LR
  B[Browser<br/>React + MapLibre] -- "POST /stream (SSE)" --> A[FastAPI]
  B -- "/locate (SSE), /weather, /photos, /trips" --> A
  A -- "structured output" --> G[Gemini<br/>+ fallback model]
  A -- geocoding --> N[Nominatim → Photon]
  A -- forecast --> W[Open-Meteo]
  A -- "lead images + licences" --> M[Wikipedia / Commons]
  A -- "trips, geocode cache, LLM call log" --> P[(Postgres on Neon)]
  B -- "vector + elevation tiles" --> T[OpenFreeMap / AWS Terrain Tiles]
```

## Stack

- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS v4, Motion, MapLibre GL v6, dnd-kit. API types are generated from FastAPI's OpenAPI spec.
- **Backend:** Python 3.13, FastAPI, Pydantic v2, Google Gen AI SDK, SQLAlchemy 2 (async) + asyncpg, Alembic, httpx.
- **Data and services:** Postgres (Neon), Gemini, Nominatim and Photon, Open-Meteo, Wikimedia, OpenFreeMap.
- **Quality:** pytest (216 tests), Vitest + Testing Library (67 tests), ruff, GitHub Actions CI.

## Local setup

Requirements: Miniconda, Node 24+.

```powershell
conda create -n trip-planner python=3.13 pip -y
conda activate trip-planner
cd backend; pip install --require-hashes -r requirements.lock; cd ..
cd frontend; npm ci; cd ..
Copy-Item .env.example .env   # then set GEMINI_API_KEY (and DATABASE_URL, optional)
cd backend; alembic upgrade head; cd ..   # creates the tables, only if DATABASE_URL is set
```

Run (two terminals):
```powershell
conda activate trip-planner; cd backend; uvicorn app.main:app --reload
cd frontend; npm run dev      # open http://localhost:5173
```

Checks:
```powershell
cd backend; .\check.ps1          # ruff format + lint + pytest
cd frontend; npm run typecheck; npm test
```

After changing any API model: `python -m scripts.export_openapi` (backend), then `npm run gen:api` (frontend). CI fails if either is stale.

## Live scripts (real API calls, run from `backend/`)

| Script | What it checks |
|---|---|
| `python -m scripts.smoke_generate` | One real generation through the full pipeline |
| `python -m scripts.smoke_stream` | Streaming over real HTTP against a running server, then save + reload |
| `python -m scripts.smoke_refine` | Generate, refine, and show what changed |
| `python -m scripts.smoke_locate` | Geocoding twice: real lookups, then cache hits |
| `python -m scripts.smoke_weather` | Plan -> forecast -> weather-aware refine |
| `python -m scripts.smoke_db` | Database connection, migration version, read/write |
| `python -m scripts.try_geocoders` | Nominatim alone vs Nominatim + Photon on real stops |
| `python -m scripts.try_photos` | Landmark photo lookups and their credits |
| `python -m scripts.llm_stats` | Summary of the LLM call log |
| `python -m scripts.run_eval [--model M] [--geo] [--refine]` | The evaluation harness; writes `evals/reports/*.json` |

## Credits

Map data © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors. Tiles by [OpenFreeMap](https://openfreemap.org) (OpenMapTiles schema). Elevation from the [AWS Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) dataset. Geocoding by Nominatim and [Photon](https://photon.komoot.io). Weather by [Open-Meteo](https://open-meteo.com). Photos from Wikimedia Commons, credited on each photo in the app; the screenshots above include CC-licensed photos by their credited authors.

Plans are AI-generated: check opening hours and prices before you go.
