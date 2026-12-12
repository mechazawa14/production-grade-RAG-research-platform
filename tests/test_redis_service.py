import json
from unittest.mock import Mock

import pytest
from redis.exceptions import RedisError

import redis_service as service


@pytest.fixture
def client(monkeypatch):
    mock_client = Mock()
    monkeypatch.setattr(service, "redis_client", mock_client)
    return mock_client


def test_redis_health_success(client):
    client.ping.return_value = True
    assert service.redis_health_check() is True


def test_redis_health_failure(client):
    client.ping.side_effect = RedisError("Unavailable")
    assert service.redis_health_check() is False


def test_cache_key_deterministic(client):
    client.get.return_value = "version1"

    key1 = service.build_cache_key(
        1, 10, "query", {"question": "Redis?", "top_k": 5}
    )

    key2 = service.build_cache_key(
        1, 10, "query", {"top_k": 5, "question": "Redis?"}
    )

    assert key1 == key2


def test_cache_isolation(client):
    client.get.return_value = "version1"

    payload = {"question": "Explain Kafka"}

    keys = {
        service.build_cache_key(1, 10, "query", payload),
        service.build_cache_key(2, 10, "query", payload),
        service.build_cache_key(1, 20, "query", payload),
        service.build_cache_key(1, 10, "summary", payload),
    }

    assert len(keys) == 4


def test_cache_version_changes_key(client):
    client.get.side_effect = ["version1", "version2"]

    payload = {"question": "Explain Kafka"}

    key1 = service.build_cache_key(1, 10, "query", payload)
    key2 = service.build_cache_key(1, 10, "query", payload)

    assert key1 != key2


def test_cache_hit(client):
    response = {"answer": "Redis is an in-memory data store"}

    client.get.return_value = json.dumps(response)

    assert service.get_cached_response("test-key") == response


def test_cache_miss(client):
    client.get.return_value = None

    assert service.get_cached_response("test-key") is None


def test_cache_storage(client):
    response = {"answer": "Kafka supports event streaming"}

    service.set_cached_response("test-key", response)

    client.set.assert_called_once_with(
        "test-key",
        json.dumps(response),
        ex=service.CACHE_TTL,
    )


def test_invalid_cached_json(client):
    client.get.return_value = "invalid-json"

    assert service.get_cached_response("test-key") is None


def test_workspace_cache_invalidation(client):
    assert service.invalidate_workspace_cache(10) is True

    args = client.set.call_args.args

    assert args[0] == "rag:version:10"
    assert len(args[1]) == 32


def test_cache_invalidation_failure(client):
    client.set.side_effect = RedisError("Unavailable")

    assert service.invalidate_workspace_cache(10) is False


@pytest.mark.parametrize(
    "count, allowed, remaining",
    [
        (1, True, 9),
        (9, True, 1),
        (10, True, 0),
        (11, False, 0),
    ],
)
def test_rate_limit_boundary(
    client, monkeypatch, count, allowed, remaining
):
    monkeypatch.setattr(service, "RATE_LIMIT", 10)

    client.eval.return_value = [count, 60]

    result = service.check_rate_limit(1)

    assert result["allowed"] is allowed
    assert result["remaining"] == remaining
    assert result["retry_after"] == 60


def test_rate_limiter_failure(client):
    client.eval.side_effect = RedisError("Unavailable")

    result = service.check_rate_limit(1)

    assert result["allowed"] is False
    assert result["unavailable"] is True
    assert result["remaining"] == 0
