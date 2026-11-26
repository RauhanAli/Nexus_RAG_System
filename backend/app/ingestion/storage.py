"""Blob storage for original uploads. Local filesystem now; same interface fits S3/GCS."""
import uuid
from pathlib import Path

from app.config import get_settings


class LocalStorage:
    def __init__(self, root: Path | None = None):
        self.root = (root or get_settings().storage_dir).resolve()

    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root not in p.parents:
            raise ValueError("Invalid storage key")
        return p

    def save(self, workspace_id: uuid.UUID, document_id: uuid.UUID, ext: str, data: bytes) -> str:
        key = f"{workspace_id}/{document_id}.{ext}"
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        return key

    def read(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)


def storage() -> LocalStorage:
    return LocalStorage()
