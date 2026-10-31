from fastapi import APIRouter

from app.api.deps import ProviderDep
from app.api.errors import ERROR_RESPONSES
from app.schemas.itinerary import Itinerary
from app.schemas.trip_request import TripRequest
from app.services.itinerary_service import generate_itinerary

router = APIRouter(prefix="/api/itineraries", tags=["itineraries"])


@router.post("/generate", response_model=Itinerary, responses=ERROR_RESPONSES)
async def generate(request: TripRequest, provider: ProviderDep) -> Itinerary:
    outcome = await generate_itinerary(provider, request)
    return outcome.itinerary
