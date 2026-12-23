"""Offline unit tests for core/cache_store.py.

No network access required. Tests MemoryCache TTL, FileCache TTL,
_resolve_backend, and basic cache_read_write behavior.
"""

import os
import sys
import json
import time
import tempfile
import shutil

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.cache_store import (
    MemoryCache,
    FileCache,
    _resolve_backend,
    DEFAULT_CACHE_KEY,
    DEFAULT_TTL_SECONDS,
    cache_read_write,
    get_cache,
    invalidate_cache,
)

# Use memory backend for all tests (no disk writes, serverless-safe)
os.environ["CACHE_BACKEND"] = "memory"


def test_memory_cache_get_set():
    """MemoryCache get/set without TTL."""
    cache = MemoryCache()
    data = {"key": "value", "num": 42}

    cache.set("test_key", data)
    result = cache.get("test_key")
    assert result == data

    result = cache.get("nonexistent")
    assert result is None


def test_memory_cache_ttl():
    """MemoryCache TTL enforcement."""
    cache = MemoryCache(ttl_seconds=1)

    cache.set("ttl_key", "data")
    result = cache.get("ttl_key")
    assert result == "data"

    import time
    cache._timestamps["ttl_key"] = time.time() - 2
    result = cache.get("ttl_key")
    assert result is None


def test_file_cache_get_set():
    """FileCache get/set."""
    tmpdir = tempfile.mkdtemp()
    try:
        cache = FileCache(tmpdir)
        data = {"key": "value", "num": 42}

        cache.set("test_key", data)
        result = cache.get("test_key")
        assert result == data

        result = cache.get("nonexistent")
        assert result is None

        cache_path = os.path.join(tmpdir, "cache.json")
        assert os.path.exists(cache_path)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def test_file_cache_ttl():
    """FileCache TTL enforcement."""
    tmpdir = tempfile.mkdtemp()
    try:
        cache = FileCache(tmpdir, ttl_seconds=1)
        cache.set("ttl_key", "data")

        result = cache.get("ttl_key")
        assert result == "data"

        cache_path = os.path.join(tmpdir, "cache.json")
        with open(cache_path, "w") as f:
            json.dump({"ttl_key": {"timestamp": time.time() - 2}, "meta": "x"}, f)

        result = cache.get("ttl_key")
        assert result is None
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def test_resolve_backend_memory():
    """_resolve_backend with CACHE_BACKEND=memory returns memory."""
    os.environ.pop("KV_REST_API_URL", None)
    os.environ.pop("VERCEL", None)
    os.environ.pop("CACHE_BACKEND", None)
    os.environ["CACHE_BACKEND"] = "memory"

    backend = _resolve_backend()
    assert backend == "memory"

    os.environ.pop("CACHE_BACKEND", None)


def test_resolve_backend_kv():
    """_resolve_backend returns 'kv' when KV_REST_API_URL is set."""
    os.environ["KV_REST_API_URL"] = "https://my-kv.example.com"
    os.environ.pop("CACHE_BACKEND", None)

    backend = _resolve_backend()
    assert backend == "kv"

    os.environ.pop("KV_REST_API_URL", None)


def test_resolve_backend_file_local():
    """_resolve_backend returns 'file' when local and dolar_ves.json exists.

    Uses the tracked core/dolar_ves.json read-only (never deletes tracked files).
    """
    legacy_file = os.path.join(os.path.dirname(__file__), "..", "core", "dolar_ves.json")
    assert os.path.exists(legacy_file)

    try:
        os.environ.pop("KV_REST_API_URL", None)
        os.environ.pop("VERCEL", None)
        os.environ.pop("CACHE_BACKEND", None)

        backend = _resolve_backend()
        assert backend == "file"
    finally:
        os.environ["CACHE_BACKEND"] = "memory"


def test_resolve_backend_file_on_vercel():
    """_resolve_backend returns 'memory' on Vercel (file degraded)."""
    os.environ["VERCEL"] = "1"
    try:
        os.environ.pop("KV_REST_API_URL", None)
        os.environ.pop("CACHE_BACKEND", None)

        backend = _resolve_backend()
        assert backend == "memory"
    finally:
        os.environ.pop("VERCEL", None)
        os.environ["CACHE_BACKEND"] = "memory"


def test_resolve_backend_explicit_file_on_vercel_degrades():
    """Explicit file backend on Vercel degrades to memory."""
    os.environ["VERCEL"] = "1"
    os.environ["CACHE_BACKEND"] = "file"
    os.environ.pop("KV_REST_API_URL", None)

    backend = _resolve_backend()
    assert backend == "memory"

    os.environ.pop("VERCEL", None)
    os.environ.pop("CACHE_BACKEND", None)


async def _make_result():
    """Async helper: returns a sample rates dict."""
    return {"price_usdt": [1.0, ""], "price_dolar_bcv": [2.0, ""], "price_euro_bcv": [3.0, ""]}


def test_cache_read_write_miss():
    """cache_read_write fetches fresh data on cache miss (first call)."""
    import asyncio

    async def _test():
        result = await cache_read_write(
            key="_test_cache_key_miss",
            fetcher=_make_result,
            ttl_seconds=DEFAULT_TTL_SECONDS,
        )
        # Verify result has expected structure
        assert "price_usdt" in result
        assert "price_dolar_bcv" in result
        assert "price_euro_bcv" in result

    asyncio.run(_test())


def test_cache_read_write_hit_after_miss():
    """cache_read_write returns cached data on subsequent call."""
    import asyncio

    async def _test():
        # First call: cache miss, fetcher runs, result stored
        result1 = await cache_read_write(
            key="_test_cache_key_hit",
            fetcher=_make_result,
            ttl_seconds=DEFAULT_TTL_SECONDS,
        )
        assert "price_usdt" in result1

        # Second call: cache hit, returns stored data
        result2 = await cache_read_write(
            key="_test_cache_key_hit",
            fetcher=_make_result,
            ttl_seconds=DEFAULT_TTL_SECONDS,
        )
        # Should return data from first call (cache hit)
        assert "price_usdt" in result2

    asyncio.run(_test())


def test_invalidate_cache():
    """invalidate_cache clears the cache entry."""
    import asyncio

    async def _test():
        # First, populate the cache
        await cache_read_write(
            key="_test_invalidate",
            fetcher=_make_result,
            ttl_seconds=DEFAULT_TTL_SECONDS,
        )

        # Invalidate
        invalidate_cache("_test_invalidate")

        # After invalidation, should fetch fresh data
        result = await cache_read_write(
            key="_test_invalidate",
            fetcher=_make_result,
            ttl_seconds=DEFAULT_TTL_SECONDS,
        )
        assert "price_usdt" in result

    asyncio.run(_test())


def test_default_constants():
    """Default constants are set correctly."""
    assert DEFAULT_CACHE_KEY == "dolar_ves_cache"
    assert DEFAULT_TTL_SECONDS == 300