import os
from fastapi.testclient import TestClient
from conftest import client
os.environ["SESSION_SECRET"] = "test-secret"
import main


def test_healthz_200(fake_connection):
    test_client = client()
    response = test_client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_healthz_503(broken_connection):
    test_client = client()
    response = test_client.get("/healthz")

    assert response.status_code == 503
    assert response.json() == {"detail": "Service unavailable"}