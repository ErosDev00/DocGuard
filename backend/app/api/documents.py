
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..models import Analysis, Detection, Document, DocumentShare, User
from ..services import files, pipeline
from ..services.core import (audit, delete_document, get_document, get_setting, visible_documents_query)
from ..schemas import ShareIn
from .deps import current_user, iso, require

router = APIRouter(prefix="/api", tags=["documents"])


def doc_out(d: Document, user: User, db: Session) -> dict:
    last = d.analyses[0] if d.analyses else None
    pending = 0
    if last:
        pending = db.scalar(select(func.count()).select_from(Detection).where(
            Detection.analysis_id == last.id, Detection.status.in_(("pending", "to_verify")))) or 0
    return {"id": d.id, "name": d.original_name, "kind": d.kind, "size": d.size, "status": d.status,
            "created_at": iso(d.created_at), "owner": d.owner.display_name, "mine": d.owner_id == user.id,
            "can_write": user.role != "reader" and (d.owner_id == user.id or user.role == "admin"),
            "last_analysis": {"id": last.id, "status": last.status, "pages_done": last.pages_done,
                              "pages_total": last.pages_total} if last else None,
            "to_review": pending, "shared_with": [s.user_id for s in d.shares]}


@router.get("/documents")
def list_documents(q: str = Query("", max_length=100), status: str = Query("", max_length=20),
                   user: User = Depends(current_user), db: Session = Depends(get_db)):
    stmt = visible_documents_query(user).order_by(Document.id.desc())
    if q:
        stmt = stmt.where(Document.original_name.ilike(f"%{q}%"))
    if status:
        stmt = stmt.where(Document.status == status)
    return [doc_out(d, user, db) for d in db.scalars(stmt).all()]


@router.post("/documents")
async def upload(files_in: list[UploadFile] = File(..., alias="files"), user: User = Depends(require("admin", "analyst")),
                 db: Session = Depends(get_db)):
    max_mb = get_setting(db, "max_upload_mb")
    results = []
    for f in files_in[:20]:
        name = (f.filename or "file").replace("\\", "/").split("/")[-1][:200]
        data = await f.read(max_mb * 1024 * 1024 + 1)
        try:
            kind, mime = files.validate(name, data, max_mb)
        except files.FileError as e:
            audit(db, user.id, "upload", "document", None, e.code)
            results.append({"name": name, "ok": False, "error": e.code})
            continue
        doc = Document(original_name=name, stored_name=files.save_encrypted(data), kind=kind, mime=mime, size=len(data),
                       sha256=files.sha256(data), owner_id=user.id)
        db.add(doc)
        db.commit()
        audit(db, user.id, "upload", "document", doc.id)
        results.append({"name": name, "ok": True, "document": doc_out(doc, user, db)})
    return results


@router.get("/documents/{doc_id}")
def get_doc(doc_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = get_document(db, user, doc_id)
    out = doc_out(d, user, db)
    out["sha256"] = d.sha256
    out["analyses"] = [{"id": a.id, "status": a.status, "created_at": iso(a.created_at), "language": a.language}
                       for a in d.analyses]
    return out


@router.delete("/documents/{doc_id}")
def remove_doc(doc_id: int, user: User = Depends(require("admin", "analyst")), db: Session = Depends(get_db)):
    d = get_document(db, user, doc_id, write=True)
    delete_document(db, d)
    audit(db, user.id, "delete_document", "document", doc_id)
    return {"ok": True}


@router.post("/documents/{doc_id}/analyze")
def analyze(doc_id: int, user: User = Depends(require("admin", "analyst")), db: Session = Depends(get_db)):
    d = get_document(db, user, doc_id, write=True)
    if d.analyses and d.analyses[0].status in ("queued", "running"):
        raise HTTPException(409, "analysis_in_progress")
    a = Analysis(document_id=d.id, created_by=user.id)
    db.add(a)
    db.commit()
    audit(db, user.id, "analyze", "analysis", a.id)
    pipeline.submit(a.id)
    return {"analysis_id": a.id}


@router.post("/documents/{doc_id}/shares")
def share(doc_id: int, body: ShareIn, user: User = Depends(require("admin", "analyst")), db: Session = Depends(get_db)):
    d = get_document(db, user, doc_id, write=True)
    target = db.get(User, body.user_id)
    if not target or not target.active or target.id == d.owner_id:
        raise HTTPException(404, "not_found")
    if not db.scalar(select(DocumentShare).where(DocumentShare.document_id == d.id, DocumentShare.user_id == target.id)):
        db.add(DocumentShare(document_id=d.id, user_id=target.id))
        db.commit()
    audit(db, user.id, "share", "document", d.id)
    return {"ok": True}


@router.delete("/documents/{doc_id}/shares/{user_id}")
def unshare(doc_id: int, user_id: int, user: User = Depends(require("admin", "analyst")), db: Session = Depends(get_db)):
    d = get_document(db, user, doc_id, write=True)
    s = db.scalar(select(DocumentShare).where(DocumentShare.document_id == d.id, DocumentShare.user_id == user_id))
    if s:
        db.delete(s)
        db.commit()
    audit(db, user.id, "unshare", "document", d.id)
    return {"ok": True}


@router.get("/directory")
def directory(user: User = Depends(require("admin", "analyst")), db: Session = Depends(get_db)):
    rows = db.scalars(select(User).where(User.active == True, User.id != user.id).order_by(User.display_name)).all()  # noqa: E712
    return [{"id": u.id, "display_name": u.display_name, "role": u.role} for u in rows]


@router.get("/dashboard")
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    docs = db.scalars(visible_documents_query(user)).all()
    ids = [d.id for d in docs]
    analyses = db.scalars(select(Analysis).where(Analysis.document_id.in_(ids)).order_by(Analysis.id.desc())).all() if ids else []
    ana_ids = [a.id for a in analyses]
    pending = db.scalar(select(func.count()).select_from(Detection).where(
        Detection.analysis_id.in_(ana_ids), Detection.status.in_(("pending", "to_verify")))) if ana_ids else 0
    by_status: dict = {}
    for a in analyses:
        by_status[a.status] = by_status.get(a.status, 0) + 1
    names = {d.id: d.original_name for d in docs}
    return {"documents": len(docs), "analyses": len(analyses), "to_review": pending or 0, "by_status": by_status,
            "recent": [{"id": a.id, "document": names[a.document_id], "status": a.status, "created_at": iso(a.created_at)}
                       for a in analyses[:8]]}
