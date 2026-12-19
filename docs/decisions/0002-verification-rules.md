# 0002 Verification rules

**Status:** accepted · owner: `backend/app/domain/verification.py`

The verifier is the only component that sets a link status. Agents and the optional model
can describe evidence. They cannot change a status.

Order of evaluation:

1. **Conflicts first.** A strong identifier (session, device, account) present on both records
   with different values is a contradiction.
   - contradiction and no strong agreement → `rejected`
   - contradiction plus some strong agreement → `needs_review`
2. **Session and device both agree** → `supported`.
3. Anything weaker → `insufficient`, listing the missing evidence.

Rules that surprise people:

- **A shared campus gateway never establishes identity.** Hundreds of people use it. It is
  recorded as context only.
- **Missing values never match.** Two records that both lack a session ID are not
  "the same session".
- **Identifiers are namespaced by source system** (`campus:device_b`). Sources link only when
  the uploader declares the same namespace.
- **One source row is one observation.** Two events with the same provenance are never
  paired and never count as independent support.
- **A link is not causation.** The UI and report say so.

Known trade-off (see the Evaluation page): genuine links that lack session evidence are
marked `insufficient` and go to human review instead of being supported.
