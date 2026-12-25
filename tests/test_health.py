def test_healthz_200(test_client, fake_connection):
    response = test_client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_healthz_503(test_client, broken_connection):
    response = test_client.get("/healthz")

    assert response.status_code == 503
    assert response.json() == {"detail": "Service unavailable"}