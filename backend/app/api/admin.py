import regex as re
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..core.security import hash_password, password_ok
from ..models import AuditLog, Category, CustomRule, User
from ..schemas import CategoryUpdateIn, RuleIn, SettingsIn, UserCreateIn, UserUpdateIn
from ..services.core import DEFAULTS, audit, get_setting, purge_expired, set_setting
from .auth import user_out
from .deps import iso, require

router = APIRouter(prefix="/api/admin", tags=["admin"])
admin = Depends(require("admin"))


@router.get("/users")
def users(_: User = admin, db: Session = Depends(get_db)):
    return [user_out(u) | {"created_at": iso(u.created_at), "locked": bool(u.locked_until)}
            for u in db.scalars(select(User).order_by(User.id)).all()]


@router.post("/users")
def create_user(body: UserCreateIn, me: User = admin, db: Session = Depends(get_db)):
    if not password_ok(body.password):
        raise HTTPException(422, "weak_password")
    if db.scalar(select(User).where(User.email == body.email)):
        raise HTTPException(409, "email_taken")
    u = User(display_name=body.display_name.strip(), email=body.email, password_hash=hash_password(body.password),
             role=body.role)
    db.add(u)
    db.commit()
    audit(db, me.id, "user_create", "user", u.id)
    return user_out(u)


@router.patch("/users/{uid}")
def update_user(uid: int, body: UserUpdateIn, me: User = admin, db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "not_found")
    if u.id == me.id and (body.active is False or (body.role and body.role != "admin")):
        raise HTTPException(409, "cannot_demote_self")
    if body.display_name:
        u.display_name = body.display_name.strip()
    if body.role:
        u.role = body.role
    if body.active is not None:
        u.active = body.active
        if body.active:
            u.locked_until, u.failed_attempts = None, 0
    if body.password:
        if not password_ok(body.password):
            raise HTTPException(422, "weak_password")
        u.password_hash = hash_password(body.password)
    u.token_version += 1  # toute modification de droits invalide les sessions en cours
    db.commit()
    audit(db, me.id, "user_update", "user", u.id)
    return user_out(u)


@router.patch("/categories/{code}")
def update_category(code: str, body: CategoryUpdateIn, me: User = admin, db: Session = Depends(get_db)):
    c = db.scalar(select(Category).where(Category.code == code))
    if not c:
        raise HTTPException(404, "not_found")
    if body.active is not None:
        c.active = body.active
    if body.threshold is not None:
        c.threshold = body.threshold
    db.commit()
    audit(db, me.id, "category_update", "category", c.id)
    return {"code": c.code, "active": c.active, "threshold": c.threshold}


def _rule_out(r: CustomRule, db: Session) -> dict:
    return {"id": r.id, "name": r.name, "pattern": r.pattern, "category": db.get(Category, r.category_id).code,
            "score": r.score, "active": r.active}


def _check_pattern(p: str) -> None:
    try:
        rx = re.compile(p)
        rx.search("A" * 5000 + "0123 4567 89 ab@cd.ef " * 50, timeout=1)  # garde-fou contre les motifs explosifs
    except (re.error, TimeoutError):
        raise HTTPException(422, "invalid_pattern")


@router.get("/rules")
def rules(_: User = admin, db: Session = Depends(get_db)):
    return [_rule_out(r, db) for r in db.scalars(select(CustomRule).order_by(CustomRule.id)).all()]


@router.post("/rules")
def add_rule(body: RuleIn, me: User = admin, db: Session = Depends(get_db)):
    cat = db.scalar(select(Category).where(Category.code == body.category))
    if not cat:
        raise HTTPException(422, "unknown_category")
    _check_pattern(body.pattern)
    r = CustomRule(name=body.name.strip(), pattern=body.pattern, category_id=cat.id, score=body.score, active=body.active)
    db.add(r)
    db.commit()
    audit(db, me.id, "rule_create", "rule", r.id)
    return _rule_out(r, db)


@router.put("/rules/{rid}")
def edit_rule(rid: int, body: RuleIn, me: User = admin, db: Session = Depends(get_db)):
    r, cat = db.get(CustomRule, rid), db.scalar(select(Category).where(Category.code == body.category))
    if not r or not cat:
        raise HTTPException(404, "not_found")
    _check_pattern(body.pattern)
    r.name, r.pattern, r.category_id, r.score, r.active = body.name.strip(), body.pattern, cat.id, body.score, body.active
    db.commit()
    audit(db, me.id, "rule_update", "rule", r.id)
    return _rule_out(r, db)


@router.delete("/rules/{rid}")
def delete_rule(rid: int, me: User = admin, db: Session = Depends(get_db)):
    r = db.get(CustomRule, rid)
    if r:
        db.delete(r)
        db.commit()
        audit(db, me.id, "rule_delete", "rule", rid)
    return {"ok": True}


@router.get("/settings")
def get_settings(_: User = admin, db: Session = Depends(get_db)):
    return {k: get_setting(db, k) for k in DEFAULTS}


@router.put("/settings")
def put_settings(body: SettingsIn, me: User = admin, db: Session = Depends(get_db)):
    for k, v in body.model_dump(exclude_none=True).items():
        set_setting(db, k, v)
    audit(db, me.id, "settings_update", "settings")
    return {k: get_setting(db, k) for k in DEFAULTS}


@router.get("/audit")
def audit_log(limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0), _: User = admin,
              db: Session = Depends(get_db)):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit).offset(offset)).all()
    return [{"id": r.id, "user_id": r.user_id, "action": r.action, "target_type": r.target_type,
             "target_id": r.target_id, "ts": iso(r.ts), "result": r.result} for r in rows]


@router.post("/purge")
def purge(me: User = admin, db: Session = Depends(get_db)):
    n = purge_expired(db)
    audit(db, me.id, "purge", "settings")
    return {"deleted_documents": n}
