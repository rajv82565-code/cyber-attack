"""Private upload storage on a local volume outside any public directory."""

from __future__ import annotations

import os
import secrets
from pathlib import Path


class PrivateStorage:
    def __init__(self, base_dir: str):
        self.base = Path(base_dir)
        self.base.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        if not key.isalnum():
            raise ValueError("Invalid storage key.")
        return self.base / key

    def save(self, data: bytes) -> str:
        key = secrets.token_hex(20)  # generated key, never the user's filename
        path = self._path(key)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(data)
        os.chmod(tmp, 0o600)
        tmp.replace(path)
        return key

    def read_text(self, key: str) -> str | None:
        path = self._path(key)
        if not path.exists():
            return None  # expired or deleted
        return path.read_bytes().decode("utf-8")

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)
