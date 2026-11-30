import asyncio
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.deps import SettingsDep
from app.api.errors import ErrorResponse
from app.photos.wikimedia import PhotoError, WikimediaPhotos, wikimedia_user_agent
from app.schemas.photos import Photo, PhotoQuery, PhotoRequest, PhotoResponse
from app.services.cache import AsyncCache, CacheBusyError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["photos"])

FOUND_TTL = 7 * 24 * 3600  # photos of landmarks rarely change
MISSING_TTL = 24 * 3600


class PhotoService:
    def __init__(self, client: WikimediaPhotos) -> None:
        self.client = client
        self.cache = AsyncCache(max_entries=4096, max_pending=64)

    async def one(self, item: PhotoQuery) -> Photo | None:
        key = (item.query.casefold(), item.exact, item.size)
        try:
            return await self.cache.get(
                key,
                lambda: self.client.find(item.query, exact=item.exact, size=item.size),
                ttl=FOUND_TTL,
                miss_ttl=MISSING_TTL,
            )
        except (PhotoError, CacheBusyError) as exc:
            # A photo is decoration: one failed lookup never fails the request.
            logger.info("photo lookup failed: %s", type(exc).__name__)
            return None

    async def aclose(self) -> None:
        await self.cache.aclose()
        await self.client.aclose()


def get_photo_service(request: Request, settings: SettingsDep) -> PhotoService:
    service = getattr(request.app.state, "photos", None)
    if service is None:
        agent = wikimedia_user_agent(settings.geocoder_user_agent, settings.geocoder_email)
        service = PhotoService(WikimediaPhotos(user_agent=agent))
        request.app.state.photos = service
    return service


PhotoServiceDep = Annotated[PhotoService, Depends(get_photo_service)]


@router.post("/photos", response_model=PhotoResponse, responses={422: {"model": ErrorResponse}})
async def photos(request: PhotoRequest, service: PhotoServiceDep) -> PhotoResponse:
    """Freely licensed landmark photos (Wikipedia lead images, served from Wikimedia Commons),
    with author and licence for attribution. Places without a suitable photo come back as null."""
    unique = {item.key: item for item in request.queries}
    try:
        async with asyncio.timeout(15):
            found = await asyncio.gather(*(service.one(item) for item in unique.values()))
    except TimeoutError:
        found = [None] * len(unique)
    return PhotoResponse(photos=dict(zip(unique, found, strict=True)))
