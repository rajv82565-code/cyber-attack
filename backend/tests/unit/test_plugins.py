import os
import time
from pathlib import Path

import pytest

from app.domain.evidence import ParseResult
from app.plugins.base import ConnectorConfigError, SourcePlugin
from app.plugins.builtin_sources import EmailPlugin, NetworkPlugin, SignInPlugin
from app.plugins.contrib.firewall import FirewallPlugin
from app.plugins.folder_watch import FolderWatchConnector
from app.plugins.registry import Registry, build_registry

FIREWALL_CSV = (
    "event_id,occurred_at,device_id,action,session_id,destination,port\n"
    "F1,2026-03-02T09:06:00+00:00,device_b,blocked,session_77,dest_alias_9,3389\n"
    "F2,2026-03-02 09:06:00,device_b,allowed,,,443\n"
)


def test_builtins_and_firewall_example_are_registered():
    reg = build_registry(["app.plugins.contrib.firewall:FirewallPlugin"], use_entry_points=False)
    assert set(reg.sources) == {"email", "sign_in", "network", "firewall"}
    assert set(reg.connectors) == {"folder_watch"}
    assert reg.problems == []


def test_firewall_plugin_parses_and_analyzes_through_public_api():
    plugin = FirewallPlugin()
    result = plugin.parse(FIREWALL_CSV, "src_fw", "campus")
    assert [e.external_id for e in result.events] == ["F1"]
    assert result.errors[0].code == "TIMESTAMP_OFFSET_MISSING"
    [f1] = result.events
    assert f1.identifiers == {"device_id": "campus:device_b", "session_id": "campus:session_77"}
    counter = iter(range(1, 99))
    [finding] = plugin.analyze(result.events, "run_x", lambda: f"run_x_f{next(counter):03d}")
    assert finding.agent == "firewall" and finding.severity == "high"
    assert "blocked" in plugin.excerpt(FIREWALL_CSV, {"row": 1})


class Broken(SourcePlugin):
    kind = "Bad Kind!"
    label = "x"
    extensions = (".x",)

    def parse(self, text, source_id, namespace):
        return ParseResult([], [], 0)

    def excerpt(self, text, ref):
        return None

    def analyze(self, events, run_id, next_id):
        return []


class Duplicate(Broken):
    kind = "email"


class FutureApi(Broken):
    kind = "future"
    api_version = 99


def test_invalid_plugins_are_skipped_not_fatal():
    reg = Registry()
    for cls in (EmailPlugin, SignInPlugin, NetworkPlugin):
        reg.add(cls, "builtin")
    reg.add(Broken, "broken")
    reg.add(Duplicate, "dup")
    reg.add(FutureApi, "future")
    reg.add(object, "not-a-plugin")
    assert set(reg.sources) == {"email", "sign_in", "network"}
    assert len(reg.problems) == 4


def test_unimportable_extra_plugin_is_reported():
    reg = build_registry(["no.such.module:Thing"], use_entry_points=False)
    assert any("no.such.module" in p for p in reg.problems)
    assert "email" in reg.sources


# --- folder watch safety ----------------------------------------------------

@pytest.fixture
def watch(tmp_path):
    connector = FolderWatchConnector(root=str(tmp_path), settle_seconds=0)
    sources = build_registry(["app.plugins.contrib.firewall:FirewallPlugin"],
                             use_entry_points=False).sources
    return connector, tmp_path, sources


@pytest.mark.parametrize("folder", ["../etc", "a/b", "/etc", "..", "a\\b", "C:", "has space"])
def test_folder_names_cannot_escape_the_inbox_root(watch, folder):
    connector, _, _ = watch
    with pytest.raises(ConnectorConfigError):
        connector.validate_config({"folder": folder}, "case_1")


def test_folder_names_are_normalised(watch):
    connector, _, _ = watch
    assert connector.validate_config({"folder": "Case-7"}, "case_1")["folder"] == "case-7"
    assert connector.validate_config({}, "case_abc")["folder"] == "case-abc"


def test_discovery_types_files_and_skips_unsafe_or_unfinished_ones(watch):
    connector, root, sources = watch
    cfg = connector.validate_config({"folder": "case-1"}, "case_1")
    connector.prepare(cfg)
    base = root / "case-1"
    (base / "sign_in").mkdir()
    (base / "sign_in" / "today.csv").write_text("x")      # typed by subfolder
    (base / "mail.eml").write_text("x")                   # unique extension -> email
    (base / "ambiguous.csv").write_text("x")              # sign_in or firewall: unknown
    (base / ".hidden.csv").write_text("x")                # hidden: skipped
    (base / "upload.csv.part").write_text("x")            # temporary: skipped
    outside = root / "secret.txt"
    outside.write_text("do not read")
    try:
        os.symlink(outside, base / "link.txt")            # symlink: never followed
    except OSError:
        pass  # Windows without symlink permission: nothing to test here
    found = {f.key: f.kind for f in connector.discover(cfg, sources)}
    assert found == {"sign_in/today.csv": "sign_in", "mail.eml": "email", "ambiguous.csv": None}


def test_recently_modified_files_wait_for_a_later_poll(tmp_path):
    connector = FolderWatchConnector(root=str(tmp_path), settle_seconds=30)
    cfg = connector.validate_config({"folder": "f"}, "case_1")
    connector.prepare(cfg)
    path = Path(tmp_path, "f", "new.eml")
    path.write_text("x")
    assert list(connector.discover(cfg, {"email": EmailPlugin()})) == []
    old = time.time() - 60
    os.utime(path, (old, old))
    assert [f.key for f in connector.discover(cfg, {"email": EmailPlugin()})] == ["new.eml"]
