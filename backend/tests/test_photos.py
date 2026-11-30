import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.photos import PhotoService, get_photo_service
from app.main import create_app
from app.photos.wikimedia import PhotoError, WikimediaPhotos, is_relevant, wikimedia_user_agent


def wiki_page(title: str, image: str | None, index: int = 1) -> dict:
    page = {"title": title, "index": index, "fullurl": f"https://en.wikipedia.org/wiki/{title}"}
    if image:
        page["pageimage"] = image
    return page


def commons_file(on_commons: bool = True) -> dict:
    if not on_commons:
        return {"query": {"pages": [{"title": "File:x.jpg", "missing": True}]}}
    return {
        "query": {
            "pages": [
                {
                    "imageinfo": [
                        {
                            "thumburl": "https://upload.wikimedia.org/thumb/x.jpg/960px-x.jpg",
                            "thumbwidth": 960,
                            "thumbheight": 640,
                            "descriptionurl": "https://commons.wikimedia.org/wiki/File:x.jpg",
                            "extmetadata": {
                                "Artist": {"value": '<a href="//x">Ana &amp; Bo</a>'},
                                "LicenseShortName": {"value": "CC BY-SA 4.0"},
                                "LicenseUrl": {
                                    "value": "https://creativecommons.org/licenses/by-sa/4.0"
                                },
                            },
                        }
                    ]
                }
            ]
        }
    }


def client_for(pages: list[dict], *, on_commons: bool = True, status: int = 200):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if status != 200:
            return httpx.Response(status)
        if request.url.host == "en.wikipedia.org":
            return httpx.Response(200, json={"query": {"pages": pages}})
        return httpx.Response(200, json=commons_file(on_commons))

    photos = WikimediaPhotos(
        user_agent="test/1", min_interval=0, transport=httpx.MockTransport(handler)
    )
    return photos, seen


def test_relevance_needs_a_shared_distinctive_word() -> None:
    assert is_relevant("Jerónimos Monastery Lisbon", "Jerónimos Monastery")
    assert is_relevant("Castelo de São Jorge", "São Jorge Castle")
    assert not is_relevant("Lunch at a local tasca", "Tasmania")
    assert not is_relevant("Evening walk by the river", "River Thames")


def test_user_agent_names_the_project() -> None:
    assert "github.com/Priyanshukv06/plan-my-trip" in wikimedia_user_agent("app/1", None)
    assert "me@example.com" in wikimedia_user_agent("app/1", "me@example.com")


async def test_search_returns_a_credited_resized_photo() -> None:
    photos, seen = client_for([wiki_page("Belém Tower", "x.jpg")])
    photo = await photos.find("Belém Tower Lisbon", size="small")
    assert photo is not None
    assert photo.url.endswith("960px-x.jpg") and photo.width == 960
    assert photo.artist == "Ana & Bo"  # HTML stripped, entities decoded
    assert photo.license == "CC BY-SA 4.0"
    assert photo.title == "Belém Tower"
    # Only freely licensed lead images are requested, and the Commons copy is resized.
    assert seen[0].url.params["pilicense"] == "free"
    assert seen[1].url.params["iiurlwidth"] == "640"
    await photos.aclose()


async def test_irrelevant_hits_and_non_commons_files_are_skipped() -> None:
    photos, _ = client_for([wiki_page("Tasmania", "t.jpg")])
    assert await photos.find("Lunch at a local tasca") is None

    photos, _ = client_for([wiki_page("Belém Tower", "x.jpg")], on_commons=False)
    assert await photos.find("Belém Tower") is None
    await photos.aclose()


async def test_exact_titles_skip_the_relevance_check() -> None:
    photos, seen = client_for([wiki_page("City Palace, Udaipur", "x.jpg")])
    assert await photos.find("City Palace, Udaipur", exact=True) is not None
    assert seen[0].url.params["titles"] == "City Palace, Udaipur"
    assert "gsrsearch" not in seen[0].url.params


async def test_upstream_errors_raise_photo_error() -> None:
    photos, _ = client_for([], status=500)
    with pytest.raises(PhotoError):
        await photos.find("Hagia Sophia")


def test_api_batches_queries_and_returns_null_for_misses() -> None:
    photos, seen = client_for([wiki_page("Hagia Sophia", "x.jpg")])
    app = create_app()
    service = PhotoService(photos)
    app.dependency_overrides[get_photo_service] = lambda: service
    with TestClient(app) as client:
        body = {
            "queries": [
                {"key": "hero", "query": "Hagia Sophia", "exact": True},
                {"key": "stop", "query": "Coffee with a view"},
                {"key": "again", "query": "hagia sophia", "exact": True},
            ]
        }
        response = client.post("/api/photos", json=body)
        assert response.status_code == 200
        found = response.json()["photos"]
        assert found["hero"]["license"] == "CC BY-SA 4.0"
        assert found["stop"] is None
        assert found["again"] == found["hero"]
        # The repeated query (different case) was served from the cache: 2 calls for the first,
        # 1 search for the miss, none for the repeat.
        assert len(seen) == 3

        assert client.post("/api/photos", json={"queries": []}).status_code == 422
        too_many = {"queries": [{"key": str(i), "query": "Rome"} for i in range(25)]}
        assert client.post("/api/photos", json=too_many).status_code == 422
