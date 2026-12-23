from urllib.parse import urlparse, parse_qs
from psycopg.rows import dict_row
import os
from unittest.mock import AsyncMock, Mock
from authlib.integrations.starlette_client import OAuthError
from httpx import Response, Request

if os.environ.get("DB_NAME") != "fwcl_ci":
    raise RuntimeError("Tests must use the FWCL test database")

os.environ["SESSION_SECRET"] = "test-secret"

import main


def test_login_page_200(test_client):
    response = test_client.get("/login")

    assert response.status_code == 200


def test_discord_login_redirect_302(test_client):
    response = test_client.get("/login/discord", follow_redirects=False)

    assert response.status_code == 302

    location = urlparse(response.headers["location"])
    
    assert location.scheme == "https"
    assert location.netloc == "discord.com"
    assert location.path == "/oauth2/authorize"

    params = parse_qs(location.query)
    assert params["redirect_uri"] == [os.environ["DISCORD_REDIRECT_URI"]]
        

def test_callback_existing_user_200(authenticated_client, test_user):
    response = authenticated_client.get("/levels")

    assert response.status_code == 200
    assert response.context["current_user"]["discord_id"] == test_user["id"]


def test_user_addition_200(login_as, unregistered_user):
    with main.get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT
                    id,
                    username
                FROM users
                WHERE discord_id = %s;
            """, (unregistered_user["id"],))

            existing_user = cur.fetchone()

    assert existing_user is None

    client = login_as(unregistered_user)

    with main.get_connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT
                    id,
                    username
                FROM users
                WHERE discord_id = %s
                AND username = %s;
            """, (unregistered_user["id"], unregistered_user["username"],))

            new_user = cur.fetchone()

    assert new_user is not None

    response = client.get("/levels")

    assert response.status_code == 200
    assert response.context["current_user"]["id"] == new_user["id"]


def test_username_collision_200(login_as, test_user, unregistered_user):
    test_user_username = test_user["username"]

    unregistered_user["username"] = test_user_username
    unregistered_user_id = unregistered_user["id"]

    client = login_as(unregistered_user)
    client_response = client.get("/levels")

    current_user = client_response.context["current_user"]

    assert client_response.status_code == 200
    assert current_user["id"] is not None
    assert current_user["discord_id"] == unregistered_user_id
    assert current_user["username"] == f"{test_user_username}_{unregistered_user_id}"
    assert current_user["discord_username"] == test_user_username

    existing_client = login_as(test_user)
    existing_response = existing_client.get("/levels")

    assert existing_response.context["current_user"]["username"] == test_user_username


def test_update_persistence_200(login_as, test_admin):
    original_username = test_admin["username"]

    test_username = "updated_username"
    test_display_name = "updated_display_username" # global_name
    test_avatar = "test_avatar"

    test_admin["username"] = test_username
    test_admin["global_name"] = test_display_name
    test_admin["avatar"] = test_avatar

    updated_client = login_as(test_admin)
    client_response = updated_client.get("/levels")

    updated_user = client_response.context["current_user"]

    assert client_response.status_code == 200
    assert updated_user["discord_id"] == test_admin["id"]
    assert updated_user["discord_username"] == test_username
    assert updated_user["discord_display_name"] == test_display_name
    assert updated_user["discord_avatar_hash"] == test_avatar
    assert updated_user["username"] == original_username
    assert updated_user["is_admin"] is True

def test_no_admin_escalation_403(login_as, test_user):
    original_username = test_user["username"]

    test_username = "updated_username"
    test_display_name = "updated_display_username" # global_name
    test_avatar = "test_avatar"

    test_user["username"] = test_username
    test_user["global_name"] = test_display_name
    test_user["avatar"] = test_avatar

    updated_client = login_as(test_user)
    client_response = updated_client.get("/levels")

    updated_user = client_response.context["current_user"]

    assert client_response.status_code == 200
    assert updated_user["discord_id"] == test_user["id"]
    assert updated_user["discord_username"] == test_username
    assert updated_user["discord_display_name"] == test_display_name
    assert updated_user["discord_avatar_hash"] == test_avatar
    assert updated_user["username"] == original_username
    assert updated_user["is_admin"] is False
    assert updated_client.get("/admin").status_code == 403


def test_optional_field_handling(login_as, unregistered_user):
    del unregistered_user["global_name"]
    del unregistered_user["avatar"]

    client = login_as(unregistered_user)
    client_response = client.get("/levels")

    user = client_response.context["current_user"]

    assert user["discord_id"] == unregistered_user["id"]
    assert client_response.status_code == 200
    assert user["discord_display_name"] is None
    assert user["discord_avatar_hash"] is None


def test_token_exchange_failure_400(test_client, monkeypatch):
    token_mock = AsyncMock(side_effect=OAuthError(error="invalid_grant"))

    user_mock = AsyncMock()

    monkeypatch.setattr(
        main.oauth.discord,
        "authorize_access_token",
        token_mock
    )

    monkeypatch.setattr(
        main.oauth.discord,
        "get",
        user_mock
    )

    response = test_client.get("/auth/discord/callback", follow_redirects=False)

    assert response.status_code == 400

    token_mock.assert_awaited_once()
    user_mock.assert_not_called()

    assert test_client.get("/admin").status_code == 401


def test_discord_api_failure_502(test_client, monkeypatch):

    discord_response = Response(
        status_code=503,
        request=Request("GET", "https://discord.com/api/users/@me")
    )

    token_mock = AsyncMock(return_value={"access_token": "test_token"})

    response_mock = AsyncMock(return_value=discord_response)

    monkeypatch.setattr(
        main.oauth.discord,
        "authorize_access_token",
        token_mock
    )

    monkeypatch.setattr(
        main.oauth.discord,
        "get",
        response_mock
    )

    response = test_client.get("/auth/discord/callback", follow_redirects=False)

    assert response.status_code == 502

    token_mock.assert_awaited_once()
    response_mock.assert_awaited_once()

    assert test_client.get("/admin").status_code == 401


def test_logout_303(login_as, test_user):
    client = login_as(test_user)

    levels_response = client.get("/levels")
    assert levels_response.status_code == 200

    csrf_token = levels_response.context["csrf_token"]

    assert levels_response.context["current_user"]["discord_id"] == test_user["id"]

    client_response = client.post(
        "/logout",
        data={"csrf_token": csrf_token},
        follow_redirects=False
        )
    
    assert client_response.status_code == 303
    assert client_response.headers["location"] == "/login"
    assert client.cookies.get("session") is None
    assert client.get("/levels").context["current_user"] is None


def test_logout_invalid_csrf_403(login_as, test_user):
    client = login_as(test_user)

    levels_response = client.get("/levels")
    assert levels_response.status_code == 200

    csrf_token = "invalid_token"

    assert levels_response.context["current_user"]["discord_id"] == test_user["id"]

    client_response = client.post(
        "/logout",
        data={"csrf_token": csrf_token},
        follow_redirects=False
        )

    assert client_response.status_code == 403
    assert client.cookies.get("session") is not None
    assert client.get("/levels").context["current_user"]["discord_id"] == test_user["id"]


def test_logout_missing_csrf_422(login_as, test_user):
    client = login_as(test_user)

    levels_response = client.get("/levels")
    assert levels_response.status_code == 200

    client_response = client.post(
        "/logout",
        follow_redirects=False
        )

    assert client_response.status_code == 422
    assert client.cookies.get("session") is not None
    assert client.get("/levels").context["current_user"]["discord_id"] == test_user["id"]


def test_logout_empty_csrf_422(login_as, test_user):
    client = login_as(test_user)

    levels_response = client.get("/levels")
    assert levels_response.status_code == 200

    client_response = client.post(
        "/logout",
        data={"csrf_token": ""},
        follow_redirects=False
        )

    assert client_response.status_code == 422
    assert client.cookies.get("session") is not None
    assert client.get("/levels").context["current_user"]["discord_id"] == test_user["id"]