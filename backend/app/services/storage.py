"""Storage adapter supporting local filesystem and Huawei Cloud OBS (esdk-obs-python)."""

from __future__ import annotations

from pathlib import Path
from typing import Union

from app.config import settings


class StorageAdapter:
    def __init__(self) -> None:
        self.backend = settings.storage_backend.strip().lower()
        self.local_root = Path(settings.local_storage_dir)
        self.local_root.mkdir(parents=True, exist_ok=True)
        self._obs_client = None

    def _get_obs_client(self):
        if self._obs_client is None:
            try:
                from obs import ObsClient  # type: ignore  # lazy optional dependency
            except ImportError as exc:
                raise RuntimeError(
                    "esdk-obs-python is required when STORAGE_BACKEND=obs. "
                    "Install esdk-obs-python or set STORAGE_BACKEND=local."
                ) from exc
            self._obs_client = ObsClient(
                access_key_id=settings.obs_access_key,
                secret_access_key=settings.obs_secret_key,
                server=settings.obs_endpoint,
            )
        return self._obs_client

    def put_bytes(self, object_key: str, data: Union[bytes, str]) -> str:
        raw = data.encode("utf-8") if isinstance(data, str) else data
        if self.backend == "obs":
            client = self._get_obs_client()
            resp = client.putContent(settings.obs_bucket, object_key, content=raw)
            if resp.status >= 300:
                raise RuntimeError(f"OBS putContent failed: {resp.errorCode} {resp.errorMessage}")
            return f"obs://{settings.obs_bucket}/{object_key}"

        dest = self.local_root / object_key
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
        return f"local://{object_key}"

    def get_bytes(self, object_key: str) -> bytes:
        if self.backend == "obs":
            client = self._get_obs_client()
            resp = client.getObject(settings.obs_bucket, object_key, loadStreamInMemory=True)
            if resp.status >= 300:
                raise FileNotFoundError(f"OBS object not found: {object_key}")
            return resp.body.buffer
        src = self.local_root / object_key
        return src.read_bytes()


storage = StorageAdapter()
