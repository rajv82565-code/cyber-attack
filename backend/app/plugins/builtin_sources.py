"""The three first-release source types, written as ordinary plugins."""

from __future__ import annotations

from app.adapters import parsers
from app.agents import email_agent, network_agent, sign_in_agent
from app.domain.evidence import SourceKind
from app.plugins.base import SourcePlugin


class EmailPlugin(SourcePlugin):
    kind = SourceKind.EMAIL.value
    label = "Email export"
    description = "Plain-text messages with Message-ID, To and Date headers, separated by -----."
    extensions = (".txt", ".eml")
    version = email_agent.AGENT_VERSION

    def parse(self, text, source_id, namespace):
        return parsers.parse_email(text, source_id, namespace)

    def excerpt(self, text, ref):
        return parsers.excerpt(SourceKind.EMAIL, text, ref)

    def analyze(self, events, run_id, next_id):
        return [email_agent.analyze(e, run_id, next_id()) for e in events]


class SignInPlugin(SourcePlugin):
    kind = SourceKind.SIGN_IN.value
    label = "Sign-in records (CSV)"
    description = ("CSV with event_id, occurred_at, account_id, outcome; "
                   "optional device_id, session_id, gateway.")
    extensions = (".csv",)
    version = sign_in_agent.AGENT_VERSION

    def parse(self, text, source_id, namespace):
        return parsers.parse_sign_in(text, source_id, namespace)

    def excerpt(self, text, ref):
        return parsers.excerpt(SourceKind.SIGN_IN, text, ref)

    def analyze(self, events, run_id, next_id):
        return sign_in_agent.analyze_all(events, run_id, next_id)


class NetworkPlugin(SourcePlugin):
    kind = SourceKind.NETWORK.value
    label = "Network records (JSON Lines)"
    description = "One JSON object per line: event_id, occurred_at, device_id, event_type."
    extensions = (".jsonl", ".ndjson")
    version = network_agent.AGENT_VERSION

    def parse(self, text, source_id, namespace):
        return parsers.parse_network(text, source_id, namespace)

    def excerpt(self, text, ref):
        return parsers.excerpt(SourceKind.NETWORK, text, ref)

    def analyze(self, events, run_id, next_id):
        return [network_agent.analyze(e, run_id, next_id()) for e in events]
