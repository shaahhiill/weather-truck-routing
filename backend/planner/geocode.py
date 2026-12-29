"""Place search through Photon. No Django code."""

import requests

SEARCH_URL = "https://photon.komoot.io/api/"
TIMEOUT_SECONDS = 8
MAX_RESULTS = 6
MIN_QUERY_LENGTH = 2
# Photon refuses clients that don't say what they are.
HEADERS = {"User-Agent": "truck-route-planner/1.0"}


class SearchUnavailable(Exception):
    """The place search service failed or timed out."""


def search_places(query: str) -> list[dict]:
    """Places in the United States that match the text, best first."""
    query = query.strip()
    if len(query) < MIN_QUERY_LENGTH:
        return []

    options = {"q": query, "limit": MAX_RESULTS, "lang": "en", "countrycode": "US"}
    try:
        response = requests.request(
            "GET", SEARCH_URL, params=options, headers=HEADERS, timeout=TIMEOUT_SECONDS
        )
        if response.status_code != 200:
            raise SearchUnavailable(f"Photon returned {response.status_code}")
        features = response.json()["features"]
    except requests.RequestException as error:
        # The full error holds the address, and with it the text searched for.
        raise SearchUnavailable(type(error).__name__) from error

    places: dict[str, dict] = {}
    seen: set[tuple[str, str]] = set()
    for feature in features:
        lon, lat = feature["geometry"]["coordinates"]
        name, county = _place_name(feature["properties"]), feature["properties"].get("county", "")
        # The same place can be listed twice, such as a city's outline and its centre.
        if (name, county) in seen:
            continue
        seen.add((name, county))
        if name in places:  # A different place with the same name.
            name = f"{name} ({county})" if county else name
        places.setdefault(name, {"name": name, "lat": lat, "lon": lon})
    return list(places.values())


def _place_name(properties: dict) -> str:
    """A readable name, such as "3400 South Pulaski Road, Chicago, Illinois"."""
    street = " ".join(properties[key] for key in ("housenumber", "street") if properties.get(key))
    parts = [properties.get("name"), street, properties.get("city"), properties.get("state")]
    return ", ".join(dict.fromkeys(part for part in parts if part))
