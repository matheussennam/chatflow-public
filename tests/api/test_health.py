from fastapi.testclient import TestClient

from app.main import create_app


def test_health_liveness():
    app = create_app()
    with TestClient(app) as c:
        resp = c.get("/health")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
