# Plugins and connected sources

SentinelMesh has two kinds of plugins:

| Kind | What it adds | Examples |
|---|---|---|
| **Source plugin** | A new evidence format: how to parse it, show the original record and summarise it | email, sign_in, network (built in), firewall (example plugin) |
| **Connector plugin** | A way to bring files in automatically | folder_watch (built in) |

Plugins only **describe** evidence. The verifier alone decides whether two events are linked,
so a plugin can never make a link "supported". Every imported file goes through the same
checks as a manual upload: size, format, encoding, row validation, private storage and audit.

## Using a connected folder

1. Open a case → **Overview** → **Connected sources** → **Connect a folder**.
2. Choose a folder name, a record type ("Mixed" uses subfolders), the identity namespace, and
   whether to start a verified analysis automatically.
3. Drop files into the folder shown on the card:

```
<WATCH_ROOT>/<folder>/
├── email/      message exports (.txt, .eml)
├── sign_in/    sign-in CSVs
├── network/    JSON Lines
├── firewall/   firewall CSVs (plugin)
└── anything.jsonl   files at the top level are typed by extension when only one type accepts it
```

The worker checks every `CONNECTOR_POLL_SECONDS` (or immediately after **Check now**). It
skips hidden and temporary files (`.part`, `.tmp`, `~`) and files changed in the last
`CONNECTOR_SETTLE_SECONDS`, so write files elsewhere and move them in, or just wait a moment.

- Each file version is imported **once**. Editing a file imports the new version as a new source.
- Rejected files appear in **import history** with the reason, and are not retried until they change.
- Files are never moved or deleted. The worker mounts the inbox read-only in Docker.
- The connector acts as the analyst who created it. If that person loses upload access,
  the connector turns itself off.

Local (VS Code) setup: add `WATCH_ROOT=./inbox` to `backend/.env`. With Docker, the repository's
`inbox/` folder is mounted for you.

## Writing a source plugin

Subclass `SourcePlugin` from `app.plugins.base`. The complete working example is
`backend/app/plugins/contrib/firewall.py`.

```python
from app.plugins.base import SourcePlugin
from app.domain.evidence import NormalizedEvent, ParseResult, RowError, SourceRef, namespaced, parse_timestamp

class DnsPlugin(SourcePlugin):
    kind = "dns"                      # stored in the database; lowercase, digits, _
    label = "DNS log (CSV)"
    description = "event_id, occurred_at, device_id, query"
    extensions = (".csv",)
    version = "1.0.0"

    def parse(self, text, source_id, namespace) -> ParseResult: ...
    def excerpt(self, text, ref) -> str | None: ...
    def analyze(self, events, run_id, next_id) -> list[AgentFinding]: ...
```

Rules the core enforces:

- `parse` must return row errors rather than raising. Timestamps need an offset
  (`parse_timestamp` does this). Use `namespaced(namespace, value)` for every identifier,
  and only these identifier names can link events: `session_id`, `device_id`, `account_id`, `gateway`.
- `analyze` must return findings whose `agent` equals your `kind` and whose event IDs and
  evidence references belong to this run. Otherwise all of the plugin's findings for that
  run are discarded and the run is marked partial.
- If your plugin raises, only your source is marked failed. Other sources still finish.

### Installing it

Either list it in the `EXTRA_PLUGINS` setting:

```dotenv
EXTRA_PLUGINS=["app.plugins.contrib.firewall:FirewallPlugin","my_package.dns:DnsPlugin"]
```

Or publish it as a package with an entry point, which SentinelMesh discovers automatically:

```toml
# my-plugin/pyproject.toml
[project.entry-points."sentinelmesh.source_plugins"]
dns = "my_package.dns:DnsPlugin"
```

Restart the API and worker. The new type appears in the upload form, connector settings
and `GET /api/v1/plugins`. Plugins that fail to load are skipped. Administrators can see
the reason in the `problems` list of `GET /api/v1/plugins`.

## Writing a connector plugin

Subclass `ConnectorPlugin` and implement `validate_config` (reject anything unsafe) and
`discover`, which yields `IncomingFile` objects. Use the entry point group
`sentinelmesh.connector_plugins`. The core does deduplication, validation, parsing, storage,
audit and auto-runs. See `app/plugins/folder_watch.py`.

Connectors must be read-only, must not block for long, and must never let a user choose an
arbitrary server path or URL without an allowlist.
