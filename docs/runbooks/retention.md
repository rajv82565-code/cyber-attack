# Retention

Define retention periods before using any real data. Track expiry for uploads, normalized
events, exports and backups. `sources.expires_at` is reserved for this purpose.

When an upload file is removed, the API returns `available: false` for its excerpts and the
UI explains that the record expired. Reports never contain raw excerpts or email bodies.
