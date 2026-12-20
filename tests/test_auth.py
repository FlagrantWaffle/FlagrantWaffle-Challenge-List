from urllib.parse import urlparse, parse_qs
import os

def test_login_page_200(test_client):
    response = test_client.get("/login")

    assert response.status_code == 200


def test_discord_login_direct_302(test_client):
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

