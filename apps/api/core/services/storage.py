from __future__ import annotations

import shutil
import uuid
from pathlib import Path
from typing import BinaryIO, Protocol

from django.conf import settings


class StorageBackend(Protocol):
    def save(self, *, filename: str, stream: BinaryIO) -> str:
        """Return storage key/path."""
        ...

    def open(self, key: str) -> Path: ...

    def delete(self, key: str) -> None: ...


class LocalStorageBackend:
    """Plain files. On Cloud Run the folder is the mounted uploads bucket (see infra/)."""

    def __init__(self, root: Path | None = None):
        self.root = Path(root or settings.LOCAL_STORAGE_ROOT)
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, *, filename: str, stream: BinaryIO) -> str:
        key = f"{uuid.uuid4().hex}_{Path(filename).name}"
        dest = self.root / key
        with dest.open("wb") as out:
            shutil.copyfileobj(stream, out)
        return key

    def open(self, key: str) -> Path:
        path = self.root / key
        if not path.exists():
            raise FileNotFoundError(key)
        return path

    def delete(self, key: str) -> None:
        path = self.root / key
        if path.exists():
            path.unlink()


def get_storage() -> StorageBackend:
    return LocalStorageBackend()
