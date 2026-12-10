import os
import json
import hashlib
import logging
import uuid

import redis

from dotenv import load_dotenv
from redis.exceptions import RedisError


load_dotenv()

logger = logging.getLogger(__name__)

REDIS_URL = os.getenv(
    "REDIS_URL",
    "redis://127.0.0.1:6379/0"
)

CACHE_TTL = int(os.getenv("CACHE_TTL_SECONDS", "600"))

RATE_LIMIT = int(os.getenv("RATE_LIMIT_REQUESTS", "10"))

RATE_WINDOW = int(
    os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60")
)


redis_client = redis.Redis.from_url(
    REDIS_URL,
    decode_responses=True,
    socket_connect_timeout=2,
    socket_timeout=2
)


# ---------- Health Check ----------

def redis_health_check():
    try:
        return redis_client.ping()
    except RedisError:
        return False


# ---------- Workspace Cache Version ----------

def get_workspace_version(workspace_id: int):

    key = f"rag:version:{workspace_id}"

    try:
        redis_client.set(
            key,
            uuid.uuid4().hex,
            nx=True
        )

        return redis_client.get(key)

    except RedisError:
        logger.warning("Redis version lookup failed")
        return None


# ---------- Cache Key Generation ----------

def build_cache_key(
    user_id: int,
    workspace_id: int,
    operation: str,
    payload: dict
):

    version = get_workspace_version(workspace_id)

    if version is None:
        return None

    serialized = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False
    )

    digest = hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()

    return (
        f"rag:cache:{user_id}:{workspace_id}:"
        f"{version}:{operation}:{digest}"
    )


# ---------- Cache Retrieval ----------

def get_cached_response(key):

    if key is None:
        return None

    try:
        value = redis_client.get(key)

        if value is not None:
            logger.info("Cache HIT")
            return json.loads(value)

        logger.info("Cache MISS")
        return None

    except (RedisError, ValueError):
        logger.warning("Cache retrieval failed")
        return None


# ---------- Cache Storage ----------

def set_cached_response(key, response):

    if key is None:
        return

    try:
        redis_client.set(
            key,
            json.dumps(response),
            ex=CACHE_TTL
        )

        logger.info("Response cached")

    except (RedisError, TypeError, ValueError):
        logger.warning("Cache storage failed")


# ---------- Cache Invalidation ----------

def invalidate_workspace_cache(workspace_id: int):

    try:
        redis_client.set(
            f"rag:version:{workspace_id}",
            uuid.uuid4().hex
        )

        logger.info(
            "Workspace %s cache invalidated",
            workspace_id
        )

        return True

    except RedisError:
        logger.warning("Cache invalidation failed")
        return False


# ---------- Atomic Rate Limiting ----------

RATE_LIMIT_SCRIPT = """
local count = redis.call('INCR', KEYS[1])

if count == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end

local ttl = redis.call('TTL', KEYS[1])

return {count, ttl}
"""


def check_rate_limit(user_id: int):

    key = f"rag:rate_limit:{user_id}"

    try:
        count, ttl = redis_client.eval(
            RATE_LIMIT_SCRIPT,
            1,
            key,
            RATE_WINDOW
        )

        return {
            "allowed": count <= RATE_LIMIT,
            "remaining": max(0, RATE_LIMIT - count),
            "retry_after": max(0, ttl)
        }

    except RedisError:
        logger.warning("Rate limiter unavailable")

        return {
            "allowed": False,
            "remaining": 0,
            "retry_after": 5,
            "unavailable": True
        }