from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import settings
from ..core.database import get_db
from ..core.security import create_token, hash_password, password_ok, verify_password
from ..models import User, now
from ..schemas import LoginIn, PasswordChangeIn, RegisterIn
from ..services.core import audit
from .deps import current_user

router = APIRouter(prefix="/api/auth", tags=["auth"])


def user_out(u: User) -> dict:
    return {"id": u.id, "display_name": u.display_name, "email": u.email, "role": u.role, "active": u.active}


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    u = db.scalar(select(User).where(User.email == body.email))
    if u and u.locked_until and u.locked_until > now():
        audit(db, u.id, "login", "user", u.id, "locked")
        raise HTTPException(423, "account_locked")
    if not u or not u.active or not verify_password(body.password, u.password_hash):
        if u:
            u.failed_attempts += 1
            if u.failed_attempts >= settings.lockout_attempts:
                u.locked_until = now() + timedelta(minutes=settings.lockout_minutes)
                u.failed_attempts = 0
            db.commit()
        audit(db, u.id if u else None, "login", "user", u.id if u else None, "denied")
        raise HTTPException(401, "invalid_credentials")  # message identique : n'indique pas si le compte existe
    u.failed_attempts, u.locked_until = 0, None
    db.commit()
    audit(db, u.id, "login", "user", u.id)
    return {"access_token": create_token(u.id, u.token_version), "user": user_out(u)}


@router.post("/logout")
def logout(user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.token_version += 1  # invalide tous les jetons émis
    db.commit()
    audit(db, user.id, "logout", "user", user.id)
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user_out(user)


@router.get("/config")
def public_config():
    return {"allow_registration": settings.allow_registration, "app_name": settings.app_name}


@router.post("/register")
def register(body: RegisterIn, db: Session = Depends(get_db)):
    if not settings.allow_registration:
        raise HTTPException(403, "registration_disabled")
    if not password_ok(body.password):
        raise HTTPException(422, "weak_password")
    if db.scalar(select(User).where(User.email == body.email)):
        raise HTTPException(409, "email_taken")
    u = User(display_name=body.display_name.strip(), email=body.email, password_hash=hash_password(body.password),
             role="reader")
    db.add(u)
    db.commit()
    audit(db, u.id, "register", "user", u.id)
    return user_out(u)


@router.post("/password")
def change_password(body: PasswordChangeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(401, "invalid_credentials")
    if not password_ok(body.new_password):
        raise HTTPException(422, "weak_password")
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1
    db.commit()
    audit(db, user.id, "password_change", "user", user.id)
    return {"access_token": create_token(user.id, user.token_version)}
