"""Discovers and validates plugins.

Sources of plugins, in order:
1. Built-in plugins in this package.
2. Installed packages advertising entry points in the groups
   `sentinelmesh.source_plugins` and `sentinelmesh.connector_plugins`.
3. Modules listed in the EXTRA_PLUGINS setting, as "module.path:ClassName".

A broken plugin is skipped and reported; it never stops the API or worker from starting.
"""

from __future__ import annotations

import importlib
import logging
from dataclasses import dataclass, field
from functools import lru_cache
from importlib.metadata import entry_points

from app.plugins.base import (
    KIND_PATTERN,
    PLUGIN_API_VERSION,
    ConnectorPlugin,
    SourcePlugin,
)

logger = logging.getLogger("sentinelmesh.plugins")

SOURCE_GROUP = "sentinelmesh.source_plugins"
CONNECTOR_GROUP = "sentinelmesh.connector_plugins"


@dataclass
class Registry:
    sources: dict[str, SourcePlugin] = field(default_factory=dict)
    connectors: dict[str, ConnectorPlugin] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)

    def source(self, kind: str) -> SourcePlugin | None:
        return self.sources.get(kind)

    def connector(self, kind: str) -> ConnectorPlugin | None:
        return self.connectors.get(kind)

    def add(self, obj: object, origin: str) -> None:
        try:
            plugin = obj() if isinstance(obj, type) else obj
        except Exception as exc:  # noqa: BLE001
            self.problems.append(f"{origin}: could not be created ({type(exc).__name__})")
            return
        if isinstance(plugin, SourcePlugin):
            target, label = self.sources, "source"
        elif isinstance(plugin, ConnectorPlugin):
            target, label = self.connectors, "connector"
        else:
            self.problems.append(f"{origin}: not a SourcePlugin or ConnectorPlugin")
            return
        kind = getattr(plugin, "kind", "")
        if getattr(plugin, "api_version", None) != PLUGIN_API_VERSION:
            self.problems.append(f"{origin}: needs plugin API {plugin.api_version}, "
                                 f"this build provides {PLUGIN_API_VERSION}")
            return
        if not KIND_PATTERN.match(kind or ""):
            self.problems.append(f"{origin}: kind '{kind}' must be lowercase letters, digits, _")
            return
        if kind in target:
            self.problems.append(f"{origin}: {label} kind '{kind}' is already registered")
            return
        if label == "source" and not plugin.extensions:
            self.problems.append(f"{origin}: declares no file extensions")
            return
        target[kind] = plugin


def _import(path: str):
    module_name, _, attr = path.partition(":")
    module = importlib.import_module(module_name)
    return getattr(module, attr) if attr else module


def build_registry(extra: list[str] | None = None, use_entry_points: bool = True) -> Registry:
    from app.plugins.builtin_sources import EmailPlugin, NetworkPlugin, SignInPlugin
    from app.plugins.folder_watch import FolderWatchConnector

    registry = Registry()
    for cls in (EmailPlugin, SignInPlugin, NetworkPlugin, FolderWatchConnector):
        registry.add(cls, f"builtin:{cls.__name__}")
    if use_entry_points:
        for group in (SOURCE_GROUP, CONNECTOR_GROUP):
            for ep in entry_points(group=group):
                try:
                    registry.add(ep.load(), f"entry point {ep.name}")
                except Exception as exc:  # noqa: BLE001
                    registry.problems.append(f"entry point {ep.name}: import failed ({type(exc).__name__})")
    for path in extra or []:
        try:
            registry.add(_import(path), path)
        except Exception as exc:  # noqa: BLE001
            registry.problems.append(f"{path}: import failed ({type(exc).__name__})")
    for problem in registry.problems:
        logger.warning("plugin_skipped", extra={"error_type": problem})
    return registry


@lru_cache
def get_registry() -> Registry:
    from app.core.settings import get_settings

    return build_registry(get_settings().extra_plugins)
