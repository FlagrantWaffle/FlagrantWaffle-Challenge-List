def test_admin_401(test_client):
    response = test_client.get("/admin")

    assert response.status_code == 401
    assert response.json() == {"detail": "You must be logged in"}


def test_admin_403(authenticated_client):
    response = authenticated_client.get("/admin")

    assert response.status_code == 403
    assert response.json() == { "detail": "Admin access required"}


def test_admin_200(admin_client):
    response = admin_client.get("/admin")

    assert response.status_code == 200