import pytest
from fastapi.testclient import TestClient

from riverscope import api


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(api, "DATA", tmp_path)
    monkeypatch.setattr(api, "INDEX", tmp_path / "missing")
    monkeypatch.delenv("LOCAL_LLM_URL", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    return TestClient(api.app)


def test_static_and_evidence(client):
    assert client.get("/").status_code == 200
    assert client.get("/api/ledger").status_code == 503
    hand = client.get("/api/hands/wsop-85").json()
    assert hand["winner"] == "Brian Rast"
    assert client.get("/api/hands/test").status_code == 404
    response = client.post(
        "/api/ask", json={"question": "How did Brian Rast win the last WSOP hand?"}
    ).json()
    assert response["mode"] == "retrieved record"
    assert response["sources"][0]["id"] == "wsop-85"
    assert "5,300,000" in response["answer"]
    assert client.post("/api/ask", json={"question": "lunar geology"}).json()["sources"] == []
    assert client.post("/api/ask", json={"question": "wsop-77777"}).json()["sources"] == []


def test_domain_search_and_bounds(client):
    assert client.get("/api/search", params={"q": "2024-12"}).json()[0]["id"] == "2024-12"
    assert client.get("/api/search", params={"q": "Mirage 1v3"}).json()[0]["id"].startswith("mirage-")
    assert client.get("/api/search", params={"q": "casino 2001-01"}).json() == []
    assert client.get("/api/search", params={"q": "M", "limit": 1000}).status_code == 422
    assert client.post("/api/ask", json={"question": "x" * 181}).status_code == 422
    assert client.get("/api/health", headers={"Host": "attacker.test"}).status_code == 400


def test_no_external_model(client, monkeypatch):
    monkeypatch.setenv("LOCAL_LLM_URL", "https://example.invalid/v1")
    assert client.post("/api/ask", json={"question": "WSOP"}).json()["mode"] == "retrieved record"
