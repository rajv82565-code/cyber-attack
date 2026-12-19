# 0001 Modular monolith with a separate worker process

**Status:** accepted

One Python codebase owns business rules and data access. The HTTP server (`app.main`) and
the background worker (`app.worker`) are separate processes that import the same modules.

Why: a four-person team can keep one set of models, one migration history and one
verification function. Analysis runs outside HTTP timeouts. Splitting into services adds
deployment and contract overhead the project does not need yet.

Dependency direction: `api → services → domain`, with `adapters` and `db` behind narrow
interfaces. `domain/` imports nothing from HTTP, the database or model clients. The
test `tests/unit/test_domain.py` checks this by running verification with none of them.
