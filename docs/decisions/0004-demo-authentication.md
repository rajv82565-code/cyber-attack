# 0004 Demo sign-in and CSRF protection

**Status:** accepted for local demonstrations only

`POST /api/v1/session` signs in as a seeded fictional account when `SEED_DEMO_USERS=true`.
Production settings validation refuses to start with demo users enabled. Replace this
endpoint with the campus identity provider. Everything else depends only on `current_user`.

The session is a signed, HTTP-only, `SameSite=Lax` cookie (`Secure` in production).
State-changing requests must send `X-Requested-With: sentinelmesh`. A cross-site form cannot
set that header, and the shared API client always sends it.
