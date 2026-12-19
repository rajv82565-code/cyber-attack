"""Demo sign-in. Real deployments replace this with the campus identity provider; the rest
of the API only depends on `current_user`."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import (
    SESSION_COOKIE,
    SESSION_MAX_AGE,
    csrf_guard,
    current_user,
    get_db,
    serializer,
)
from app.core.errors import Forbidden, NotAuthenticated
from app.core.settings import Settings, get_settings
from app.db.models import User
from app.schemas.api import SessionIn, UserOut

router = APIRouter(tags=["session"])


@router.get("/session/demo-users", response_model=list[UserOut])
def demo_users(db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    if not settings.seed_demo_users:
        raise Forbidden("Demo sign-in is disabled.", "DEMO_DISABLED")
    return [UserOut(id=u.id, display_name=u.display_name, role=u.role)
            for u in db.scalars(select(User).order_by(User.id))]


@router.post("/session", response_model=UserOut, dependencies=[Depends(csrf_guard)])
def sign_in(body: SessionIn, response: Response, db: Session = Depends(get_db),
            settings: Settings = Depends(get_settings)):
    if not settings.seed_demo_users:
        raise Forbidden("Demo sign-in is disabled.", "DEMO_DISABLED")
    user = db.get(User, body.user_id)
    if user is None:
        raise NotAuthenticated("Unknown demo account.", "UNKNOWN_USER")
    response.set_cookie(SESSION_COOKIE, serializer(settings).dumps(user.id), max_age=SESSION_MAX_AGE,
                        httponly=True, samesite="lax", secure=settings.app_env == "production",
                        path="/")
    return UserOut(id=user.id, display_name=user.display_name, role=user.role)


@router.get("/session", response_model=UserOut)
def who_am_i(user: User = Depends(current_user)):
    return UserOut(id=user.id, display_name=user.display_name, role=user.role)


@router.delete("/session", status_code=204, dependencies=[Depends(csrf_guard)])
def sign_out(response: Response):
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.status_code = 204
    return response
