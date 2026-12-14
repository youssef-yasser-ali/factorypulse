import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health_endpoint(client: AsyncClient):
    resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["ai_mode"] == "mock"


@pytest.mark.asyncio
async def test_register_login_and_me(client: AsyncClient):
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "eng@factorypulse.io",
            "full_name": "Maya Lin",
            "password": "Password123!",
        },
    )
    assert reg.status_code == 201
    reg_data = reg.json()
    assert reg_data["user"]["role"] == "engineer"
    assert reg_data["access_token"]

    # Duplicate email rejected
    dup = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "eng@factorypulse.io",
            "full_name": "Maya Lin",
            "password": "Password123!",
        },
    )
    assert dup.status_code == 409

    # Login succeeds
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "eng@factorypulse.io", "password": "Password123!"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    # /me succeeds with token and fails without/invalid token
    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "eng@factorypulse.io"

    bad_me = await client.get(
        "/api/v1/auth/me", headers={"Authorization": "Bearer invalid.token.here"}
    )
    assert bad_me.status_code == 401
