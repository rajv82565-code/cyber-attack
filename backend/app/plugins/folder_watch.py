"""Folder-watch connector: imports evidence files dropped into a case's inbox folder.

Safety rules:
- Every watched folder lives inside WATCH_ROOT. Users choose a folder *name*, never a path,
  so a connector can't read arbitrary server files. Symlinks are never followed.
- Read-only: files are never moved, changed or deleted. Dedupe is by path + content hash.
- Files still being written (modified within the settle time), hidden files and temporary
  files are skipped until a later poll.

Layout inside the watched folder:
    <folder>/<file>            type from the connector's fixed type, or a unique file extension
    <folder>/<type>/<file>     type from the subfolder name, e.g. sign_in/today.csv
"""

from __future__ import annotations

import os
import re
import stat
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from app.plugins.base import ConnectorConfigError, ConnectorPlugin, IncomingFile, SourcePlugin

FOLDER_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,59}$")
NAMESPACE_RE = re.compile(r"^[a-z0-9_-]{1,60}$")
TEMP_SUFFIXES = (".tmp", ".part", ".partial", ".crdownload", ".swp", "~")
MAX_FILES_PER_POLL = 50


class FolderWatchConnector(ConnectorPlugin):
    kind = "folder_watch"
    label = "Folder watch"
    description = ("Imports new evidence files dropped into this case's inbox folder. "
                   "Put each type in a subfolder named after it, e.g. sign_in/.")
    version = "1.0.0"

    def __init__(self, root: str | None = None, settle_seconds: float | None = None):
        self._root = root
        self._settle = settle_seconds

    # Settings are read lazily so tests and deployments can configure them.
    @property
    def root(self) -> Path:
        if self._root is None:
            from app.core.settings import get_settings

            return Path(get_settings().watch_root).resolve()
        return Path(self._root).resolve()

    @property
    def settle_seconds(self) -> float:
        if self._settle is None:
            from app.core.settings import get_settings

            return get_settings().connector_settle_seconds
        return self._settle

    def validate_config(self, config: dict[str, Any], case_id: str) -> dict[str, Any]:
        folder = str(config.get("folder") or case_id.replace("case_", "case-")).strip().lower()
        if not FOLDER_RE.match(folder):
            raise ConnectorConfigError(
                "Folder name may use lowercase letters, digits, - and _ (no slashes).", "folder")
        namespace = str(config.get("namespace") or "case").strip().lower()
        if not NAMESPACE_RE.match(namespace):
            raise ConnectorConfigError("Identity namespace may use lowercase letters, digits, - and _.",
                                       "namespace")
        kind = config.get("kind") or None
        return {"folder": folder, "namespace": namespace, "kind": kind,
                "auto_run": bool(config.get("auto_run", True))}

    def folder_path(self, config: dict[str, Any]) -> Path:
        root = self.root
        path = (root / config["folder"]).resolve()
        if path.parent != root:
            raise ConnectorConfigError("The folder must be directly inside the inbox root.", "folder")
        return path

    def prepare(self, config: dict[str, Any]) -> None:
        path = self.folder_path(config)
        if path.is_symlink():
            raise ConnectorConfigError("The inbox folder may not be a link.", "folder")
        path.mkdir(parents=True, exist_ok=True)

    def discover(self, config: dict[str, Any], source_kinds: dict[str, SourcePlugin]
                 ) -> Iterator[IncomingFile]:
        base = self.folder_path(config)
        if not base.is_dir() or base.is_symlink():
            return
        now = time.time()
        yielded = 0
        for entry_path, type_hint in self._candidates(base, source_kinds):
            if yielded >= MAX_FILES_PER_POLL:
                return  # the rest are picked up on the next poll
            try:
                info = os.lstat(entry_path)
            except FileNotFoundError:
                continue
            if not stat.S_ISREG(info.st_mode):
                continue  # skips symlinks, devices and folders
            if now - info.st_mtime < self.settle_seconds:
                continue  # probably still being written
            relative = entry_path.relative_to(base).as_posix()
            kind = config.get("kind") or type_hint or self._kind_from_extension(entry_path.name,
                                                                                 source_kinds)
            yielded += 1
            yield IncomingFile(key=relative, filename=entry_path.name, kind=kind, size=info.st_size,
                               modified_at=info.st_mtime,
                               read=lambda p=entry_path: _read_no_follow(p))

    def _candidates(self, base: Path, source_kinds: dict[str, SourcePlugin]):
        for entry in sorted(os.scandir(base), key=lambda e: e.name):
            if _ignored(entry.name):
                continue
            if entry.is_dir(follow_symlinks=False):
                hint = entry.name if entry.name in source_kinds else None
                for child in sorted(os.scandir(entry.path), key=lambda e: e.name):
                    if not _ignored(child.name) and not child.is_dir(follow_symlinks=False):
                        yield Path(child.path), hint
            else:
                yield Path(entry.path), None

    @staticmethod
    def _kind_from_extension(name: str, source_kinds: dict[str, SourcePlugin]) -> str | None:
        matches = [k for k, p in source_kinds.items() if name.lower().endswith(p.extensions)]
        return matches[0] if len(matches) == 1 else None


def _ignored(name: str) -> bool:
    return name.startswith((".", "~$")) or name.lower().endswith(TEMP_SUFFIXES)


def _read_no_follow(path: Path) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as fh:
        return fh.read()
