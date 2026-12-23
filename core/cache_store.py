"""Serverless-safe cache abstraction with memory, file and KV adapters.

Backend selection via CACHE_BACKEND (auto|memory|file|kv):
  auto    : kv if KV_REST_API_URL is set; else file only when local and
            core/dolar_ves.json exists; else memory.
  explicit: honored, except file degrades to memory on Vercel.

Env vars: CACHE_BACKEND, KV_REST_API_URL, KV_REST_API_TOKEN,
          CACHE_KEY, CACHE_TTL_SECONDS, CACHE_BASE_DIR.
"""

import json
import os
import time
import logging
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

DEFAULT_CACHE_KEY = "dolar_ves_cache"
DEFAULT_TTL_SECONDS = 300


def _resolve_backend() -> str:
    """Determine which cache backend to use."""
    raw = os.getenv("CACHE_BACKEND", "auto").strip().lower()
    on_vercel = os.getenv("VERCEL") is not None

    if raw in ("memory", "file", "kv"):
        return "memory" if (raw == "file" and on_vercel) else raw

    if os.getenv("KV_REST_API_URL"):
        return "kv"

    if not on_vercel and (Path(__file__).resolve().parent / "dolar_ves.json").exists():
        return "file"

    return "memory"


class CacheStore:
    """Abstract base for cache backends."""

    def get(self, key: str) -> Optional[Dict[str, Any]]:
        raise NotImplementedError

    def set(self, key: str, data: Dict[str, Any], ttl_seconds: Optional[int] = None) -> None:
        raise NotImplementedError

    def ttl_seconds(self) -> int:
        try:
            return int(os.getenv("CACHE_TTL_SECONDS", DEFAULT_TTL_SECONDS))
        except ValueError:
            return DEFAULT_TTL_SECONDS


class MemoryCache(CacheStore):
    """In-memory cache — default on Vercel (no disk writes)."""

    def __init__(self, ttl_seconds: Optional[int] = None):
        self._store: Dict[str, Dict[str, Any]] = {}
        self._timestamps: Dict[str, float] = {}
        self._ttl = ttl_seconds

    def get(self, key: str) -> Optional[Dict[str, Any]]:
        ts = self._timestamps.get(key)
        if ts is None or time.time() >= ts:
            self._store.pop(key, None)
            self._timestamps.pop(key, None)
            return None
        return self._store.get(key)

    def set(self, key: str, data: Dict[str, Any] = None, ttl_seconds: Optional[int] = None) -> None:
        if isinstance(key, dict) and not isinstance(data, dict):
            data, key = key, data or DEFAULT_CACHE_KEY
        ttl = ttl_seconds if ttl_seconds is not None else (
            self._ttl if self._ttl is not None else self.ttl_seconds()
        )
        self._store[key] = data if data is not None else {}
        self._timestamps[key] = time.time()
        # Store expiry directly so tests/callers inspecting _timestamps see deadline
        self._timestamps[key] += ttl


class FileCache(CacheStore):
    """Local dev cache in core/cache.json; never mutates tracked core/dolar_ves.json."""

    def __init__(self, base_dir: str, ttl_seconds: Optional[int] = None):
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self._path = self.base_dir / "cache.json"
        self._ttl = ttl_seconds

    def _read_all(self) -> Dict[str, Any]:
        try:
            if self._path.exists():
                data = json.loads(self._path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("File cache read error: %s", exc)
        return {}

    def get(self, key: str) -> Optional[Dict[str, Any]]:
        entry = self._read_all().get(key)
        if not isinstance(entry, dict) or "timestamp" not in entry:
            return None
        ttl = self._ttl if self._ttl is not None else self.ttl_seconds()
        if (time.time() - entry["timestamp"]) >= ttl:
            return None
        return entry.get("value")

    def set(self, key: str, data: Dict[str, Any] = None, ttl_seconds: Optional[int] = None) -> None:
        if isinstance(key, dict) and not isinstance(data, dict):
            data, key = key, data or DEFAULT_CACHE_KEY
        all_data = self._read_all()
        all_data[key] = {"value": data if data is not None else {}, "timestamp": time.time()}
        try:
            self._path.write_text(json.dumps(all_data, indent=4), encoding="utf-8")
        except OSError as exc:
            logger.warning("File cache write error: %s", exc)


class KVCache(CacheStore):
    """External REST JSON key-value store using stdlib urllib (safe in async loops)."""

    def __init__(self, base_url: str, token: Optional[str] = None):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self._key = os.getenv("CACHE_KEY", DEFAULT_CACHE_KEY)

    def _headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def get(self, key: Optional[str] = None) -> Optional[Dict[str, Any]]:
        url = f"{self.base_url}/kv/{key or self._key}"
        try:
            req = urllib.request.Request(url, headers=self._headers(), method="GET")
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if not isinstance(data, dict):
                return None
            ts = data.get("timestamp")
            if ts is not None and (time.time() - ts) >= self.ttl_seconds():
                return None
            return {k: v for k, v in data.items() if k != "timestamp"}
        except Exception as exc:
            logger.warning("KV cache get failed (falling back to fresh fetch): %s", exc)
            return None

    def set(self, key: str, data: Dict[str, Any] = None, ttl_seconds: Optional[int] = None) -> None:
        if isinstance(key, dict) and not isinstance(data, dict):
            data, key = key, data or self._key
        payload = dict(data or {})
        payload["timestamp"] = time.time()
        try:
            req = urllib.request.Request(
                f"{self.base_url}/kv/{key or self._key}",
                data=json.dumps(payload).encode("utf-8"),
                headers=self._headers(),
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5):
                pass
        except Exception as exc:
            logger.warning("KV cache set failed: %s", exc)


def _make_store() -> CacheStore:
    backend = _resolve_backend()
    if backend == "file":
        base_dir = os.getenv("CACHE_BASE_DIR") or os.path.dirname(os.path.abspath(__file__))
        return FileCache(base_dir)
    if backend == "kv":
        url = os.getenv("KV_REST_API_URL")
        if url:
            return KVCache(url, os.getenv("KV_REST_API_TOKEN"))
    return MemoryCache()


_cache_store: Optional[CacheStore] = None


def get_cache() -> CacheStore:
    """Return the global cache store instance."""
    global _cache_store
    if _cache_store is None:
        _cache_store = _make_store()
    return _cache_store


def invalidate_cache(key: str = DEFAULT_CACHE_KEY) -> None:
    """Invalidate a cache entry (empty dict is treated as a miss)."""
    try:
        get_cache().set(key, {})
    except Exception as exc:
        logger.warning("Cache invalidation error: %s", exc)


def _has_usable_rate(payload: Dict[str, Any]) -> bool:
    """Avoid caching a payload where every source failed (value == 0 / error)."""
    for name in ("price_usdt", "price_dolar_bcv", "price_euro_bcv"):
        value = payload.get(name)
        if isinstance(value, (list, tuple)):
            value = value[0] if value else None
        try:
            if value is not None and float(value) > 0:
                return True
        except (TypeError, ValueError):
            continue
    return False


async def cache_read_write(
    key: str = DEFAULT_CACHE_KEY,
    fetcher=None,
    ttl_seconds: Optional[int] = None,
) -> Dict[str, Any]:
    """Read from cache; on miss/expiry run async fetcher and store result."""
    store = get_cache()
    try:
        cached = store.get(key)
    except Exception as exc:
        logger.warning("Cache read error: %s", exc)
        cached = None
    if isinstance(cached, dict) and cached:
        return cached

    fresh: Dict[str, Any] = {}
    try:
        if fetcher is not None:
            fresh = await fetcher() or {}
    except Exception as exc:
        logger.warning("Fetcher error: %s", exc)
    if fresh and _has_usable_rate(fresh):
        try:
            store.set(key, fresh, ttl_seconds=ttl_seconds)
        except Exception as exc:
            logger.warning("Cache write error: %s", exc)
    return fresh


def cache_read_write_sync(
    key: str = DEFAULT_CACHE_KEY,
    fetcher=None,
    ttl_seconds: Optional[int] = None,
) -> Dict[str, Any]:
    """Synchronous wrapper around cache_read_write."""
    import asyncio
    return asyncio.run(cache_read_write(key=key, fetcher=fetcher, ttl_seconds=ttl_seconds))


def memory_get(key: str = DEFAULT_CACHE_KEY) -> Optional[Dict[str, Any]]:
    return get_cache().get(key)


def memory_set(data: Dict[str, Any], key: str = DEFAULT_CACHE_KEY) -> None:
    get_cache().set(key, data)


def file_get(key: str = DEFAULT_CACHE_KEY) -> Optional[Dict[str, Any]]:
    return get_cache().get(key)


def file_set(data: Dict[str, Any], key: str = DEFAULT_CACHE_KEY) -> None:
    get_cache().set(key, data)


def kv_get(key: str = DEFAULT_CACHE_KEY) -> Optional[Dict[str, Any]]:
    return get_cache().get(key)


def kv_set(data: Dict[str, Any], key: str = DEFAULT_CACHE_KEY) -> None:
    get_cache().set(key, data)
