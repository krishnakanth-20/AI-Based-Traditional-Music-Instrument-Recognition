"""Atomic per-account and per-IP limits with a fail-closed Redis backend."""

from hashlib import sha256
from math import ceil

from fastapi import HTTPException
from redis import Redis, RedisError
from redis.backoff import NoBackoff
from redis.retry import Retry

LIMIT = """
local blocked = 0
for _,key in ipairs(KEYS) do
    if tonumber(redis.call('GET', key) or '0') >= tonumber(ARGV[1]) then
        local ttl = redis.call('PTTL', key)
        if ttl < 0 then redis.call('PEXPIRE', key, ARGV[2]); ttl = tonumber(ARGV[2]) end
        blocked = math.max(blocked, ttl, 1)
    end
end
if blocked > 0 then return blocked end
for _,key in ipairs(KEYS) do
    if redis.call('INCR', key) == 1 then redis.call('PEXPIRE', key, ARGV[2]) end
end
return 0
"""


def redis_client(settings):
    return Redis.from_url(
        settings.redis_url.get_secret_value(), socket_timeout=1, socket_connect_timeout=1,
        retry=Retry(NoBackoff(), 0),
    )


class RedisRateLimiter:
    def __init__(self, client, prefix, message, *, limit, window):
        self.client = client
        self.prefix = prefix
        self.message = message
        self.limit = limit
        self.window = window

    def check(self, *clients):
        keys = [self.prefix + sha256(item.encode()).hexdigest() for item in clients]
        try:
            retry_ms = self.client.eval(LIMIT, len(keys), *keys, self.limit, self.window * 1000)
        except RedisError:
            raise HTTPException(503, "Rate limit service is unavailable", headers={"Retry-After": "5"}) from None
        if retry_ms:
            raise HTTPException(429, self.message, headers={"Retry-After": str(max(1, ceil(retry_ms / 1000)))})
