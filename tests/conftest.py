import os
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.testclient import TestClient
from psycopg.errors import OperationalError

if os.environ.get("DB_NAME") != "fwcl_ci":
    raise RuntimeError("Tests must use the FWCL test database")

os.environ["SESSION_SECRET"] = "test-secret"

import main


class FakeConnection:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        pass

    def execute(self, query, params = None):
        return None


class BrokenConnection:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        pass

    def execute(self, query, params = None):
        raise OperationalError("database unavailable")


@pytest.fixture
def user_factory(verify_test_database):
    created_users = []

    def create_user(username, discord_id, is_admin=False):

        with main.get_connection() as conn:
            conn.execute(
                """
                INSERT INTO users (
                    username,
                    discord_id,
                    discord_username,
                    discord_display_name,
                    is_admin
                )
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    username,
                    discord_id,
                    username,
                    username,
                    is_admin
                )
            )
            conn.commit()

        created_users.append(username)

        return {
            "id": discord_id,
            "username": username,
            "global_name": username,
            "avatar": None
        }

    yield create_user

    with main.get_connection() as conn:
        for username in created_users:
            conn.execute(
                "DELETE FROM users WHERE username = %s",
                (username,)
            )
        conn.commit()


@pytest.fixture
def login_as(test_client, monkeypatch):

    def login(discord_user):

        discord_response = Mock()
        discord_response.json.return_value = discord_user

        with monkeypatch.context() as patch:
            patch.setattr(
                main.oauth.discord,
                "authorize_access_token",
                AsyncMock(return_value={"access_token": "test-token"})
            )

            patch.setattr(main.oauth.discord, "get", AsyncMock(return_value=discord_response))
            response = test_client.get("/auth/discord/callback", follow_redirects=False)

        assert response.status_code == 303
        assert response.headers["location"] == "/levels"

        return test_client

    return login


@pytest.fixture(scope="session")
def verify_test_database():
    with main.get_connection() as conn:
        result = conn.execute("""
            SELECT current_database(), current_user;
        """).fetchone()

        assert result == ("fwcl_ci", "fwcl_ci"), (
            "Unsafe database connection. Tests aborted."
        )


@pytest.fixture
def unregistered_user(verify_test_database):
    user = {
        "id": "100000000000000003",
        "username": "unregistered_user",
        "global_name": "unregistered_user",
        "avatar": None
    }

    yield user

    with main.get_connection() as conn:
        conn.execute(
            "DELETE FROM users WHERE discord_id = %s",
            (user["id"],)
        )
        conn.commit()


@pytest.fixture
def test_user(user_factory):
    return user_factory(
        "test_user",
        "100000000000000001"
    )


@pytest.fixture
def test_admin(user_factory):
    return user_factory(
        "test_admin",
        "100000000000000002",
        is_admin=True
    )



@pytest.fixture
def test_client():
    with TestClient(main.app, base_url="https://localhost") as client:
        yield client


@pytest.fixture
def authenticated_client(login_as, test_user):
    return login_as(test_user)


@pytest.fixture
def admin_client(login_as, test_admin):
    return login_as(test_admin)



@pytest.fixture
def fake_connection(monkeypatch):
    fake_connection = FakeConnection()
    monkeypatch.setattr(main, "get_connection", lambda: fake_connection)
    return fake_connection


@pytest.fixture
def broken_connection(monkeypatch):
    broken_connection = BrokenConnection()
    monkeypatch.setattr(main, "get_connection", lambda: broken_connection)
    return broken_connection