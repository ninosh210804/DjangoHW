"""A cache that never breaks a request."""

import logging

from redis.exceptions import RedisError

from django.core.cache import cache

logger = logging.getLogger(__name__)


def get_cached(key: str) -> object | None:
    """The value from the cache, or ``None`` when there is none.

    If Redis is down the answer is ``None`` too: the caller reads the
    database, and the user gets the data instead of a 500.
    """
    try:
        return cache.get(key)
    except RedisError:
        logger.warning('Cache is down, reading "%s" from the database', key)
        return None


def set_cached(key: str, value: object, timeout: int) -> None:
    """Put the value into the cache; a cache that is down is skipped."""
    try:
        cache.set(key, value, timeout)
    except RedisError:
        logger.warning('Cache is down, "%s" was not saved', key)
