"""Severity rules and reliability estimates.

Severity uses named levels with published rules. No percentage is shown as the
probability of compromise.
"""

from __future__ import annotations

from enum import StrEnum

SCORING_VERSION = "1.0.0"


class Severity(StrEnum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


SEVERITY_RULES = {
    "email": "high: 3+ suspicious indicators; medium: 1-2 indicators; info: none.",
    "sign_in": "medium: failed sign-in or unfamiliar device; low: success with missing "
               "history; info: success on a known device.",
    "network": "high: exfiltration-like or scanning event type; medium: other unusual type; "
               "info: routine type.",
}

HIGH_RISK_NETWORK = {"data_exfiltration", "port_scan", "unusual_outbound", "c2_beacon"}
ROUTINE_NETWORK = {"dns_query", "http_request", "tls_handshake", "routine"}


def email_severity(indicator_count: int) -> Severity:
    if indicator_count >= 3:
        return Severity.HIGH
    if indicator_count >= 1:
        return Severity.MEDIUM
    return Severity.INFO


def sign_in_severity(outcome: str, device_known: bool | None) -> Severity:
    if outcome != "success" or device_known is False:
        return Severity.MEDIUM
    if device_known is None:
        return Severity.LOW
    return Severity.INFO


def network_severity(event_type: str) -> Severity:
    if event_type in HIGH_RISK_NETWORK:
        return Severity.HIGH
    if event_type in ROUTINE_NETWORK:
        return Severity.INFO
    return Severity.MEDIUM


def reliability_estimate(correct: int, reviewed: int) -> float:
    """Laplace-smoothed task reliability: (correct + 1) / (reviewed + 2).

    Use only to order comparable findings for review. It never overrides conflicting
    evidence. Show the sample size alongside it.
    """
    if reviewed < 0 or correct < 0 or correct > reviewed:
        raise ValueError("Need 0 <= correct <= reviewed.")
    return (correct + 1) / (reviewed + 2)
