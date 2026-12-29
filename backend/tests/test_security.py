"""Limits, error messages and logs that protect the service and its visitors."""

import pytest
import requests

from tests.conftest import raises


@pytest.mark.parametrize(
    ("body", "content_type", "status"),
    [("{broken", "application/json", 400), ("x=1", "text/plain", 415)],
)
def test_unreadable_requests_get_the_usual_error_shape(
    client, services, body, content_type, status
):
    response = client.post("/api/plan", body, content_type=content_type)

    assert response.status_code == status
    assert response.json() == {"message": "The request could not be read.", "fields": {}}


def test_one_visitor_cannot_plan_without_limit(client, services):
    def plan():
        return client.post("/api/plan", {}, content_type="application/json")

    assert {plan().status_code for _ in range(20)} == {400}

    blocked = plan()
    assert blocked.status_code == 429
    assert "Too many requests" in blocked.json()["message"]
    assert client.get("/api/health").status_code == 200


def test_logs_do_not_contain_what_people_search_for(client, services, caplog):
    services["photon"] = raises(requests.ConnectionError("https://example.test/?q=my+home"))

    assert client.get("/api/geocode", {"q": "my home"}).status_code == 503
    assert "ConnectionError" in caplog.text
    assert "my" not in caplog.text.replace("+", " ").split()
    assert "home" not in caplog.text
