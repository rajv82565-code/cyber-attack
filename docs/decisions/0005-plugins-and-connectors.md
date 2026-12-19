# 0005 Plugin system and connected sources

**Status:** accepted

Source types and automatic inputs are plugins discovered at startup (built-ins, Python
entry points, or the `EXTRA_PLUGINS` setting). The three first-release formats are ordinary
built-in plugins, so they go through the same path as any extension.

Boundaries that stay in the core:

- **Link status.** Plugins produce observations only; `verify_link` is unchanged.
- **Trust checks.** Size and format limits, binary and archive rejection, encoding, the finding
  contract and case-scoped references are enforced by the core for every plugin.
- **Failure isolation.** A plugin that fails to load is skipped. A plugin that raises during
  analysis marks only its own source as failed, and the run becomes `partial`.

The first connector is folder watch. Users pick a folder *name* inside `WATCH_ROOT`, never a
path. Symlinks are not followed, and the worker's mount is read-only. Imports are
idempotent on (connector, relative path, content hash). A connector acts with its creator's
permissions, re-checked on every poll.
