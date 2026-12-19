"""Request-scoped dependencies: DB session, caller identity, CSRF guard."""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import Depends, Request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy.orm import Session

from app.adapters.storage import PrivateStorage
from app.core.errors import Forbidden, NotAuthenticated
from app.core.settings import Settings, get_settings
from app.db.models import User
from app.db.session import session_factory

SESSION_COOKIE = "sm_session"
SESSION_MAX_AGE = 8 * 3600
CSRF_HEADER = "x-requested-with"
CSRF_VALUE = "sentinelmesh"


def get_db() -> Iterator[Session]:
    """One transaction per request: commit on success, roll back on any error."""
    db = session_factory()()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_storage(settings: Settings = Depends(get_settings)) -> PrivateStorage:
    return PrivateStorage(settings.private_upload_dir)


def serializer(settings: Settings) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.session_secret or "dev-only-secret", salt="session")


def current_user(request: Request, db: Session = Depends(get_db),
                 settings: Settings = Depends(get_settings)) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise NotAuthenticated("Sign in to continue.", "SESSION_MISSING")
    try:
        user_id = serializer(settings).loads(token, max_age=SESSION_MAX_AGE)
    except SignatureExpired as exc:
        raise NotAuthenticated("Your session expired. Sign in again.", "SESSION_EXPIRED") from exc
    except BadSignature as exc:
        raise NotAuthenticated("Sign in to continue.", "SESSION_INVALID") from exc
    user = db.get(User, user_id)
    if user is None:
        raise NotAuthenticated("Sign in to continue.", "SESSION_INVALID")
    return user


def csrf_guard(request: Request) -> None:
    """State-changing requests must carry a custom header a cross-site form cannot set."""
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        if request.headers.get(CSRF_HEADER, "").lower() != CSRF_VALUE:
            raise Forbidden("Missing request header X-Requested-With.", "CSRF_HEADER_MISSING")


def request_id(request: Request) -> str:
    return request.state.request_id
