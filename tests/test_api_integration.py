import os
import uuid

import httpx
import pytest


pytestmark = pytest.mark.integration

BASE_URL = os.getenv(
    "TEST_API_URL",
    "http://localhost:3000/api",
).rstrip("/")


@pytest.fixture(scope="module")
def client():
    with httpx.Client(
        base_url=BASE_URL + "/",
        timeout=30.0,
    ) as session:
        yield session


def create_test_user(client):
    email = f"test-{uuid.uuid4().hex}@example.com"
    password = "IntegrationTest123!"

    response = client.post(
        "register",
        json={"email": email, "password": password},
    )

    assert response.status_code in (200, 201), response.text

    response = client.post(
        "login",
        json={"email": email, "password": password},
    )

    assert response.status_code == 200, response.text

    token = response.json()["access_token"]

    return {"Authorization": f"Bearer {token}"}


def test_api_health(client):
    response = client.get("")

    assert response.status_code == 200


def test_redis_health(client):
    response = client.get("health/redis")

    assert response.status_code == 200


def test_kafka_health(client):
    response = client.get("health/kafka")

    assert response.status_code == 200


def test_unauthenticated_access(client):
    response = client.get("workspaces")

    assert response.status_code in (401, 403)


def test_invalid_token(client):
    response = client.get(
        "workspaces",
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code in (401, 403)


def test_workspace_ownership(client):
    owner = create_test_user(client)
    outsider = create_test_user(client)

    response = client.post(
        "workspaces",
        headers=owner,
        json={"name": "Automated Integration Test"},
    )

    assert response.status_code in (200, 201), response.text

    data = response.json()
    workspace_id = data.get("id", data.get("workspace_id"))

    assert workspace_id is not None, data

    path = f"workspaces/{workspace_id}"

    try:
        response = client.get(path, headers=owner)

        assert response.status_code == 200

        response = client.get(path, headers=outsider)

        assert response.status_code == 404

        response = client.delete(path, headers=outsider)

        assert response.status_code == 404

        response = client.get(path, headers=owner)

        assert response.status_code == 200

    finally:
        response = client.delete(path, headers=owner)
        assert response.status_code in (200, 204), response.text
