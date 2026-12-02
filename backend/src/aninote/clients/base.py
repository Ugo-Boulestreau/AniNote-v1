"""Accès au cache commun aux clients externes."""

import asyncio
from collections.abc import Awaitable, Callable
import logging
import sqlite3
from typing import Protocol

from pydantic import BaseModel, ValidationError


class ResponseCache(Protocol):
    def get(self, key: str) -> str | None: ...

    def put(self, key: str, payload: str, ttl: int) -> None: ...


class ClientBase:
    def __init__(self, cache: ResponseCache, *, provider: str) -> None:
        self._cache = cache
        self._provider = provider
        self._logger = logging.getLogger(f"uvicorn.error.aninote.{provider.lower()}")

    async def _get[Result: BaseModel](
        self,
        *,
        key: str,
        operation: str,
        model: type[Result],
        ttl: int,
        fetch: Callable[[], Awaitable[Result]],
        refresh: bool = False,
        cache_exclude: set[str] | None = None,
    ) -> Result:
        if not refresh:
            cached = await self._read_cache(key, operation, model)
            if cached is not None:
                return cached

        result = await fetch()
        await self._write_cache(key, operation, result, ttl, exclude=cache_exclude)
        return result

    async def _read_cache[Result: BaseModel](
        self, key: str, operation: str, model: type[Result],
    ) -> Result | None:
        try:
            cached = await asyncio.to_thread(self._cache.get, key)
            if cached is not None:
                result = model.model_validate_json(cached)
                self._logger.info("%s cache hit operation=%s", self._provider, operation)
                return result
        except (sqlite3.Error, OSError, ValidationError):
            self._logger.warning("%s lecture du cache ignorée operation=%s", self._provider, operation)
        return None

    async def _write_cache(
        self, key: str, operation: str, result: BaseModel, ttl: int, *, exclude: set[str] | None = None,
    ) -> None:
        try:
            await asyncio.to_thread(self._cache.put, key, result.model_dump_json(exclude=exclude), ttl)
        except (sqlite3.Error, OSError):
            self._logger.warning("%s écriture du cache ignorée operation=%s", self._provider, operation)
