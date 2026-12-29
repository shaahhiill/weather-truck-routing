"""The health endpoint and the response headers the map depends on."""


def test_health_reports_ok(client):
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_rejects_other_methods(client):
    assert client.post("/api/health").status_code == 405


def test_referrer_policy_lets_openstreetmap_serve_tiles(client):
    response = client.get("/api/health")

    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
