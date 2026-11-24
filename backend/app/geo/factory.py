from app.config import Settings
from app.db.database import Database
from app.geo.cache import CachedGeocoder
from app.geo.nominatim import NominatimGeocoder


def build_geocoder(settings: Settings, db: Database | None) -> CachedGeocoder:
    if settings.geocoder_provider != "nominatim":
        raise ValueError(f"unknown GEOCODER_PROVIDER {settings.geocoder_provider!r}")
    inner = NominatimGeocoder(
        base_url=settings.nominatim_url,
        user_agent=settings.geocoder_user_agent,
        email=settings.geocoder_email,
    )
    # One instance per process: it owns the 1-request-per-second limiter and the memory cache.
    return CachedGeocoder(inner, db, max_pending=settings.geocode_max_pending)
