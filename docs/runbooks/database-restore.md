# Database backup and restore

Backup: `docker compose exec db pg_dump -U sentinelmesh -Fc sentinelmesh > backup.dump`

Restore into a fresh volume:

```bash
docker compose stop api worker
docker compose exec -T db pg_restore -U sentinelmesh -d sentinelmesh --clean < backup.dump
docker compose run --rm api uv run alembic upgrade head
docker compose start api worker
```

Uploaded files live in the `uploads` volume. Back it up at the same time, or evidence
excerpts will show as unavailable. Test a restore on a copy before relying on it.
