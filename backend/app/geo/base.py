"""Provider-neutral geocoding types. Services depend only on this module."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class GeoPoint:
    lat: float
    lng: float


@dataclass(frozen=True)
class GeoArea:
    """A place with its bounding box (south/west/north/east in degrees)."""

    center: GeoPoint
    south: float
    west: float
    north: float
    east: float

    def expanded(self, fraction: float = 0.5, minimum_degrees: float = 0.3) -> "GeoArea":
        """A larger box around the same center, so nearby day trips still count as inside."""
        pad_lat = max((self.north - self.south) * fraction, minimum_degrees)
        pad_lng = max((self.east - self.west) * fraction, minimum_degrees)
        return GeoArea(
            center=self.center,
            south=max(self.south - pad_lat, -90.0),
            west=max(self.west - pad_lng, -180.0),
            north=min(self.north + pad_lat, 90.0),
            east=min(self.east + pad_lng, 180.0),
        )

    def cache_key(self) -> str:
        return f"{self.south:.1f},{self.west:.1f},{self.north:.1f},{self.east:.1f}"


class GeocodeError(Exception):
    """The geocoding service failed (network, 5xx, rate limit). Never cached."""


class Geocoder(Protocol):
    name: str

    async def search(self, query: str, *, within: GeoArea | None = None) -> GeoArea | None:
        """Best match for `query` (restricted to `within` if given), or None if not found."""
        ...
