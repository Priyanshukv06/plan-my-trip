"""Landmark photos from Wikipedia and Wikimedia Commons (free, no API key).

Flow for one query:
1. Wikipedia finds the article (exact title, or full-text search) and its lead image, limited to
   freely licensed files (`pilicense=free`).
2. Commons returns a resized copy of that file plus its author and licence, which the UI shows
   as attribution. Files that aren't on Commons (local, non-free uploads) are skipped.

Wikimedia's API etiquette asks for an identifying User-Agent and modest request rates; both are
enforced here, and results are cached by the caller.
"""

import asyncio
import html
import re
import time
import unicodedata
from typing import Any

import httpx

from app.schemas.photos import Photo

WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
WIDTHS = {"small": 640, "large": 1600}
_STOPWORDS = {
    "the", "and", "for", "with", "from", "into", "tour", "visit", "walk", "lunch", "dinner",
    "breakfast", "evening", "morning", "afternoon", "local", "city", "old", "new", "day",
    "trip", "explore", "museum", "park", "street", "market", "square", "palace", "temple",
    "church", "fort", "castle", "lake", "beach", "tower", "garden", "gardens",
    "river", "view", "views", "viewpoint", "sunset", "sunrise", "cruise", "boat", "food",
    "coffee", "drinks", "shopping", "area", "quarter", "district", "centre", "center",
    "downtown", "waterfront", "harbour", "harbor", "hike", "hiking", "trail", "bridge",
    "bay", "sea", "bar", "art", "inn", "spa", "hot", "top", "big", "our", "you", "all", "out",
    "way", "two", "one", "see",
}  # fmt: skip


class PhotoError(Exception):
    pass


def wikimedia_user_agent(base: str, contact: str | None) -> str:
    """Wikimedia blocks generic agents; theirs must name the tool and give a way to reach you."""
    reach = (
        f"https://github.com/Priyanshukv06/plan-my-trip; {contact}"
        if contact
        else "https://github.com/Priyanshukv06/plan-my-trip"
    )
    return f"{base} ({reach}) httpx"


def _fold(text: str) -> str:
    """Lower-case and strip accents, so "Jerónimos" matches "Jeronimos"."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def distinctive_words(text: str) -> set[str]:
    words = set(re.findall(r"[a-z0-9]{3,}", _fold(text)))
    return words - _STOPWORDS


def is_relevant(query: str, article_title: str) -> bool:
    """A search hit counts only if it shares a distinctive word with what was asked for.

    This keeps "Lunch at a local tasca" from returning a random article's photo. A query made only
    of generic words ("evening walk by the river") gets no photo at all.
    """
    wanted = distinctive_words(query)
    return bool(wanted and wanted & set(re.findall(r"[a-z0-9]{3,}", _fold(article_title))))


def _plain(value: str | None, limit: int = 200) -> str | None:
    if not value:
        return None
    text = html.unescape(re.sub(r"<[^>]+>", "", value)).strip()
    text = re.sub(r"\s+", " ", text)
    return text[:limit] or None


def _artist(value: str | None) -> str | None:
    """The author's name, or None for Commons' "No machine-readable author provided" filler."""
    text = _plain(value, 80)
    return None if text and text.lower().startswith("no machine-readable") else text


class WikimediaPhotos:
    def __init__(
        self,
        *,
        user_agent: str,
        timeout_seconds: float = 8.0,
        max_concurrent: int = 2,
        min_interval: float = 0.12,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client = httpx.AsyncClient(
            headers={"User-Agent": user_agent, "Accept": "application/json"},
            timeout=timeout_seconds,
            transport=transport,
            follow_redirects=True,
        )
        self._slots = asyncio.Semaphore(max_concurrent)
        self._min_interval = min_interval
        self._next_start = 0.0
        self._pace = asyncio.Lock()

    async def _paced(self) -> None:
        """Spaces request starts out, so a batch of lookups never bursts at Wikimedia."""
        async with self._pace:
            delay = self._next_start - time.monotonic()
            if delay > 0:
                await asyncio.sleep(delay)
            self._next_start = time.monotonic() + self._min_interval

    async def _get(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        query = {"format": "json", "formatversion": 2, "maxlag": 5, **params}
        async with self._slots:
            for attempt in range(2):
                await self._paced()
                try:
                    response = await self._client.get(url, params=query)
                except httpx.HTTPError as exc:
                    raise PhotoError(f"wikimedia request failed: {exc!r}") from exc
                if response.status_code != 429 or attempt == 1:
                    break
                # Told to slow down: wait as asked (capped), then try once more.
                retry_after = response.headers.get("retry-after", "1")
                await asyncio.sleep(min(float(retry_after) if retry_after.isdigit() else 1.0, 3.0))
        if response.status_code != 200:
            raise PhotoError(f"wikimedia returned HTTP {response.status_code}")
        try:
            return response.json()
        except ValueError as exc:
            raise PhotoError("wikimedia returned invalid JSON") from exc

    async def find(self, query: str, *, exact: bool = False, size: str = "large") -> Photo | None:
        params: dict[str, Any] = {
            "action": "query",
            "prop": "pageimages|info",
            "piprop": "name",
            "pilicense": "free",
            "inprop": "url",
            "redirects": 1,
        }
        if exact:
            params["titles"] = query
        else:
            params.update(generator="search", gsrsearch=query, gsrlimit=3, gsrnamespace=0)
        data = await self._get(WIKIPEDIA_API, params)
        pages = sorted(data.get("query", {}).get("pages", []), key=lambda p: p.get("index", 0))
        for page in pages:
            file_name = page.get("pageimage")
            if not file_name or page.get("missing"):
                continue
            if not exact and not is_relevant(query, page.get("title", "")):
                continue
            photo = await self._file(file_name, size)
            if photo is not None:
                return photo.model_copy(
                    update={"article_url": page.get("fullurl"), "title": page.get("title")}
                )
        return None

    async def _file(self, file_name: str, size: str) -> Photo | None:
        data = await self._get(
            COMMONS_API,
            {
                "action": "query",
                "titles": f"File:{file_name}",
                "prop": "imageinfo",
                "iiprop": "url|size|extmetadata",
                "iiurlwidth": WIDTHS.get(size, WIDTHS["large"]),
                "iiextmetadatafilter": "Artist|LicenseShortName|LicenseUrl",
            },
        )
        pages = data.get("query", {}).get("pages", [])
        info = (pages[0].get("imageinfo") or [None])[0] if pages else None
        if not info or not info.get("thumburl"):
            return None  # not on Commons (e.g. a local non-free upload): skip it
        meta = info.get("extmetadata", {})
        return Photo(
            url=info["thumburl"],
            width=info.get("thumbwidth") or info.get("width") or 0,
            height=info.get("thumbheight") or info.get("height") or 0,
            file_url=info.get("descriptionurl"),
            artist=_artist(meta.get("Artist", {}).get("value")),
            license=_plain(meta.get("LicenseShortName", {}).get("value"), 60),
            license_url=_plain(meta.get("LicenseUrl", {}).get("value"), 300),
        )

    async def aclose(self) -> None:
        await self._client.aclose()
