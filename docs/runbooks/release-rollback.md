# Release and rollback

- Each feature lands as its own reversible change.
- Test migrations on a copy of the database first.
- To roll back application code, redeploy the previous image tag. Roll the schema
  *forward* with a new migration rather than editing or downgrading historical ones.
- API v1 stays additive. A breaking change needs a documented migration period and `/api/v2`.
