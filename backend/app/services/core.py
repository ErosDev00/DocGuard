"""Services transverses : audit, paramètres, droits d'accès, suppression, rétention."""
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import settings
from ..models import (Analysis, AppSetting, AuditLog, Document, DocumentShare, Export, User, now)
from . import files

DEFAULTS = {"max_upload_mb": settings.max_upload_mb, "retention_days": settings.retention_days,
            "ocr_langs": settings.ocr_langs, "ocr_min_quality": settings.ocr_min_quality}


def audit(db: Session, user_id: int | None, action: str, target_type: str = "", target_id: int | None = None,
          result: str = "ok") -> None:
    db.add(AuditLog(user_id=user_id, action=action, target_type=target_type, target_id=target_id, result=result))
    db.commit()


def get_setting(db: Session, key: str):
    row = db.get(AppSetting, key)
    default = DEFAULTS[key]
    if row is None:
        return default
    return type(default)(row.value)


def set_setting(db: Session, key: str, value) -> None:
    row = db.get(AppSetting, key)
    if row:
        row.value = str(value)
    else:
        db.add(AppSetting(key=key, value=str(value)))
    db.commit()


# ---------- contrôle d'accès (toujours côté serveur) ----------
def get_document(db: Session, user: User, doc_id: int, write: bool = False) -> Document:
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(404, "not_found")
    is_owner = doc.owner_id == user.id
    if user.role == "admin" or is_owner:
        if write and user.role == "reader":
            raise HTTPException(403, "forbidden")
        return doc
    shared = db.scalar(select(DocumentShare).where(DocumentShare.document_id == doc_id,
                                                   DocumentShare.user_id == user.id))
    if shared and not write:
        return doc
    raise HTTPException(404 if not shared else 403, "not_found" if not shared else "forbidden")


def get_analysis(db: Session, user: User, analysis_id: int, write: bool = False) -> Analysis:
    a = db.get(Analysis, analysis_id)
    if a is None:
        raise HTTPException(404, "not_found")
    get_document(db, user, a.document_id, write)
    return a


def visible_documents_query(user: User):
    q = select(Document)
    if user.role == "admin":
        return q
    shared = select(DocumentShare.document_id).where(DocumentShare.user_id == user.id)
    return q.where((Document.owner_id == user.id) | (Document.id.in_(shared)))


def can_see_values(user: User, doc: Document, sensitivity: int) -> bool:
    """Lecteurs : valeurs toujours masquées. Catégories à accès renforcé : propriétaire ou admin seulement."""
    if user.role == "reader":
        return False
    if sensitivity >= 3:
        return user.role == "admin" or doc.owner_id == user.id
    return True


# ---------- suppression & rétention ----------
def delete_document(db: Session, doc: Document) -> None:
    names = [doc.stored_name]
    for a in doc.analyses:
        names += [e.storage_name for e in a.exports]
    db.delete(doc)
    db.commit()
    for n in names:
        files.remove(n)


def purge_expired(db: Session) -> int:
    """Supprime documents et exports au-delà de la durée de rétention (0 = conservation illimitée)."""
    days = get_setting(db, "retention_days")
    count = 0
    if days > 0:
        limit = now() - timedelta(days=days)
        for doc in db.scalars(select(Document).where(Document.created_at < limit)).all():
            delete_document(db, doc)
            count += 1
    for ex in db.scalars(select(Export).where(Export.expires_at.is_not(None), Export.expires_at < now())).all():
        files.remove(ex.storage_name)
        db.delete(ex)
    db.commit()
    return count
