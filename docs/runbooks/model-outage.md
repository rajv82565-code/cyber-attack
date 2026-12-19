# Local model outage

Symptoms: runs finish as `partial` with stage `model: failed`, and `/health/ready` reports
`"model": "unavailable"`.

Impact: none on link statuses. Deterministic explanations are kept. Case browsing is
unaffected because the model never gates readiness.

Actions: check `docker compose --profile model ps ollama` and confirm the model in
`OLLAMA_MODEL` is pulled. To stop flagging runs as partial in the meantime, set
`MODEL_ENABLED=false` and restart the worker.
