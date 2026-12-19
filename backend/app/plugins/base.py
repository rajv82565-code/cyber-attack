"""Public plugin API.

A plugin adds a new kind of evidence (a *source plugin*) or a new way to bring evidence in
automatically (a *connector plugin*) without changing core code. Plugins:

- only parse and describe records. They never set link status (the verifier owns that).
- must not open links, run attachments or contact recorded destinations.
- receive uploaded content as untrusted text.

See docs/plugins.md for a step-by-step guide.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any, ClassVar

from app.agents.contracts import AgentFinding
from app.domain.evidence import NormalizedEvent, ParseResult

PLUGIN_API_VERSION = 1
KIND_PATTERN = re.compile(r"^[a-z][a-z0-9_]{1,29}$")


class SourcePlugin(ABC):
    """One evidence format: how to parse it, show it and summarise it."""

    api_version: ClassVar[int] = PLUGIN_API_VERSION
    kind: ClassVar[str]  # stable identifier stored in the database, e.g. "firewall"
    label: ClassVar[str]  # shown in the UI, e.g. "Firewall log (CSV)"
    description: ClassVar[str] = ""
    extensions: ClassVar[tuple[str, ...]]  # e.g. (".csv",)
    version: ClassVar[str] = "1.0.0"

    @abstractmethod
    def parse(self, text: str, source_id: str, namespace: str) -> ParseResult:
        """Turn raw text into normalized events plus row-level errors. Never raise for bad rows."""

    @abstractmethod
    def excerpt(self, text: str, ref: dict[str, Any]) -> str | None:
        """Return the original text for one event reference, or None if it no longer exists."""

    @abstractmethod
    def analyze(self, events: list[NormalizedEvent], run_id: str,
                next_id: Callable[[], str]) -> list[AgentFinding]:
        """The source agent: one or more findings about these events."""


@dataclass(frozen=True)
class IncomingFile:
    """A file a connector found and wants imported."""

    key: str  # stable identity within the connector, e.g. relative path
    filename: str
    kind: str | None  # source plugin kind, or None if it could not be determined
    size: int
    modified_at: float
    read: Callable[[], bytes]


class ConnectorConfigError(ValueError):
    def __init__(self, message: str, field: str | None = None):
        super().__init__(message)
        self.field = field


class ConnectorPlugin(ABC):
    """Brings records in automatically. The core handles dedupe, validation, parsing, audit."""

    api_version: ClassVar[int] = PLUGIN_API_VERSION
    kind: ClassVar[str]
    label: ClassVar[str]
    description: ClassVar[str] = ""
    version: ClassVar[str] = "1.0.0"

    @abstractmethod
    def validate_config(self, config: dict[str, Any], case_id: str) -> dict[str, Any]:
        """Check and normalise the user's settings. Raise ConnectorConfigError if invalid."""

    @abstractmethod
    def discover(self, config: dict[str, Any], source_kinds: dict[str, SourcePlugin]
                 ) -> Iterator[IncomingFile]:
        """Yield files that are ready to import. Must be read-only and must not block for long."""

    def prepare(self, config: dict[str, Any]) -> None:  # noqa: B027 - optional hook
        """Optional: create anything the connector needs (e.g. its folder)."""
