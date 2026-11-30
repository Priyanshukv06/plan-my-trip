"""Live check of the photo lookup against Wikipedia/Commons: python -m scripts.try_photos"""

import asyncio

from app.config import get_settings
from app.photos.wikimedia import WikimediaPhotos, wikimedia_user_agent

CASES = [
    ("City Palace, Udaipur", True),
    ("Kinkaku-ji", True),
    ("Belém Tower", True),
    ("Table Mountain", True),
    ("Machu Picchu", True),
    ("Hallgrímskirkja", True),
    ("Temple of Literature, Hanoi", True),
    ("Queenstown, New Zealand", True),
    ("Palacio de Bellas Artes", True),
    ("Hagia Sophia", True),
    ("Jerónimos Monastery Lisbon", False),
    ("Castelo de São Jorge Lisbon", False),
    ("Lunch at a local tasca Lisbon", False),
    ("Udaipur", False),
]


async def main() -> None:
    settings = get_settings()
    client = WikimediaPhotos(
        user_agent=wikimedia_user_agent(settings.geocoder_user_agent, settings.geocoder_email)
    )
    try:
        for query, exact in CASES:
            try:
                photo = await client.find(query, exact=exact, size="small")
            except Exception as exc:
                print(f"{query!r:40} -> error {exc}")
                continue
            if photo is None:
                print(f"{query!r:40} -> none")
            else:
                credit = f"{photo.license} | {photo.artist}"
                print(f"{query!r:40} -> {photo.title} | {credit} | {photo.url[:90]}")
    finally:
        await client.aclose()


if __name__ == "__main__":
    asyncio.run(main())
