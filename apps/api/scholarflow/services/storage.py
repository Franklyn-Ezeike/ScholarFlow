"""File storage abstraction: local disk or Supabase Storage (REST). Keys are namespaced by user id."""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

import httpx

from ..core.config import get_settings
from ..core.errors import ProviderError


class Storage(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def get(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...


class LocalStorage:
    def __init__(self, root: str):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root not in p.parents:  # path traversal guard
            raise ValueError("invalid storage key")
        return p

    def put(self, key, data, content_type):
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def get(self, key):
        return self._path(key).read_bytes()

    def delete(self, key):
        self._path(key).unlink(missing_ok=True)


class SupabaseStorage:
    """Uses the Storage REST API with the service-role key (server-side only)."""

    def __init__(self, url: str, service_key: str, bucket: str):
        self.bucket = bucket
        self._c = httpx.Client(base_url=f"{url.rstrip('/')}/storage/v1", timeout=60,
                               headers={"Authorization": f"Bearer {service_key}", "apikey": service_key})

    def put(self, key, data, content_type):
        r = self._c.post(f"/object/{self.bucket}/{key}", content=data,
                         headers={"Content-Type": content_type, "x-upsert": "true"})
        if r.status_code >= 400:
            raise ProviderError(f"Supabase Storage upload failed ({r.status_code})")

    def get(self, key):
        r = self._c.get(f"/object/{self.bucket}/{key}")
        if r.status_code >= 400:
            raise ProviderError(f"Supabase Storage download failed ({r.status_code})")
        return r.content

    def delete(self, key):
        self._c.delete(f"/object/{self.bucket}/{key}")


_cached: Storage | None = None


def get_storage() -> Storage:
    global _cached
    if _cached is None:
        s = get_settings()
        if s.storage_backend == "supabase":
            assert s.supabase_url and s.supabase_service_key
            _cached = SupabaseStorage(s.supabase_url, s.supabase_service_key, s.supabase_bucket)
        else:
            _cached = LocalStorage(s.storage_dir)
    return _cached


def set_storage(s: Storage | None) -> None:
    global _cached
    _cached = s
