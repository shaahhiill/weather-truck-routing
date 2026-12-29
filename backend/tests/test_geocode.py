"""Place search, replayed from a saved Photon response."""

import requests

from tests.conftest import always, fixture, raises


def test_suggestions_have_readable_names(client, services):
    services["photon"] = always(200, fixture("photon_springfield.json"))
    places = client.get("/api/geocode", {"q": "springfield"}).json()["places"]

    names = [place["name"] for place in places]
    assert "Springfield, Illinois" in names
    assert "Springfield, Missouri" in names
    assert len(names) == len(set(names))
    assert -90 < places[0]["lat"] < 90 and places[0]["lon"] < -65


def test_the_county_is_shown_only_when_two_places_share_a_name(client, services):
    def town(county):
        return {
            "geometry": {"coordinates": [-90, 40]},
            "properties": {"name": "Union", "state": "Iowa", "county": county},
        }

    services["photon"] = always(200, {"features": [town("Hardin"), town("Hardin"), town("Clay")]})
    places = client.get("/api/geocode", {"q": "union"}).json()["places"]

    assert [place["name"] for place in places] == ["Union, Iowa", "Union, Iowa (Clay)"]


def test_search_says_who_is_asking_and_stays_in_the_united_states(client, services):
    def handler(options):
        assert options["headers"]["User-Agent"]
        assert options["params"]["countrycode"] == "US"
        return always(200, {"features": []})(options)

    services["photon"] = handler
    assert client.get("/api/geocode", {"q": "nowhere"}).json() == {"places": []}


def test_short_text_is_not_sent(client, services):
    assert client.get("/api/geocode", {"q": " a "}).json() == {"places": []}
    assert client.get("/api/geocode").json() == {"places": []}


def test_repeat_searches_are_cached_but_failures_are_not(client, services):
    services["photon"] = raises(requests.Timeout())
    failed = client.get("/api/geocode", {"q": "springfield"})
    assert failed.status_code == 503
    assert "Place search" in failed.json()["message"]

    services["photon"] = always(200, fixture("photon_springfield.json"))
    first = client.get("/api/geocode", {"q": "springfield"}).json()
    services.clear()
    assert client.get("/api/geocode", {"q": "Springfield "}).json() == first
