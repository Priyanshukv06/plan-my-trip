from app.config import Settings
from app.db.database import Database
from app.geo.cache import CachedGeocoder
from app.geo.nominatim import NominatimGeocoder
from app.geo.photon import ChainGeocoder, PhotonGeocoder


def build_geocoder(settings: Settings, db: Database | None) -> CachedGeocoder:
    if settings.geocoder_provider != "nominatim":
        raise ValueError(f"unknown GEOCODER_PROVIDER {settings.geocoder_provider!r}")
    if settings.geocoder_fallback not in ("", "photon"):
        raise ValueError(f"unknown GEOCODER_FALLBACK {settings.geocoder_fallback!r}")
    inner = NominatimGeocoder(
        base_url=settings.nominatim_url,
        user_agent=settings.geocoder_user_agent,
        email=settings.geocoder_email,
    )
    if settings.geocoder_fallback == "photon":
        # Photon's looser matching finds many local sights Nominatim misses.
        inner = ChainGeocoder(inner, PhotonGeocoder(user_agent=settings.geocoder_user_agent))
    # One instance per process: it owns the rate limiters and the memory cache.
    return CachedGeocoder(inner, db, max_pending=settings.geocode_max_pending)
