"""Live comparison: Nominatim alone vs Nominatim + Photon on real stops.

python -m scripts.try_geocoders
"""

import asyncio

from app.config import get_settings
from app.geo.nominatim import NominatimGeocoder
from app.geo.photon import ChainGeocoder, PhotonGeocoder

TRIPS = {
    "Udaipur, India": [
        "Jag Mandir, Jag Mandir Island, Lake Pichola, Udaipur",
        "Upre by 1559 AD, Lake Palace Road, Udaipur",
        "Bagore Ki Haveli, Gangaur Ghat, Udaipur",
        "Sajjangarh Monsoon Palace, Udaipur",
        "Saheliyon Ki Bari, Udaipur",
        "Ambrai Ghat, Udaipur",
        "Hathi Pol Bazaar, Udaipur",
        "Fateh Sagar Lake, Udaipur",
    ],
    "Lisbon, Portugal": [
        "Miradouro da Senhora do Monte, Graça, Lisbon",
        "Time Out Market, Cais do Sodré, Lisbon",
        "Cervejaria Ramiro, Lisbon",
        "LX Factory, Alcântara, Lisbon",
    ],
}


async def main() -> None:
    settings = get_settings()
    agent = settings.geocoder_user_agent
    nominatim = NominatimGeocoder(
        base_url=settings.nominatim_url, user_agent=agent, email=settings.geocoder_email
    )
    chain = ChainGeocoder(nominatim, PhotonGeocoder(user_agent=agent))
    totals = {"nominatim": 0, "chain": 0, "stops": 0}
    try:
        for destination, stops in TRIPS.items():
            area = await nominatim.search(destination)
            within = area.expanded() if area else None
            for query in stops:
                alone = await nominatim.search(query, within=within)
                both = await chain.search(query, within=within)
                specific_alone = alone is not None and alone.precision != "area"
                specific_both = both is not None and both.precision != "area"
                totals["stops"] += 1
                totals["nominatim"] += specific_alone
                totals["chain"] += specific_both
                print(
                    f"{query[:55]:55} nominatim={'yes' if specific_alone else 'no ':3} "
                    f"chain={'yes' if specific_both else 'no'}"
                )
    finally:
        await chain.aclose()
    print(totals)


if __name__ == "__main__":
    asyncio.run(main())
