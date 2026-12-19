"""Structured logs. Message bodies, secrets and personal identifiers are never logged."""

from __future__ import annotations

import json
import logging

SAFE_FIELDS = ("request_id", "run_id", "stage", "duration_ms", "result_code", "retry_count",
               "method", "path", "status", "error_type", "job_id")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {"level": record.levelname, "event": record.getMessage(), "logger": record.name}
        for name in SAFE_FIELDS:
            if hasattr(record, name):
                payload[name] = getattr(record, name)
        return json.dumps(payload)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level.upper())
