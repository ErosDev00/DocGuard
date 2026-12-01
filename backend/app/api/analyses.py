import json
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..export import redact as redactor
from ..export import report
from ..models import Analysis, Category, Detection, Export, Validation, User, now
from ..ocr.engine import boxes_for_span
from ..schemas import ExportIn, ManualDetectionIn, ReviewIn
from ..services import files
from ..services.core import audit, can_see_values, get_analysis, get_document, get_setting
from .deps import current_user, iso, require

router = APIRouter(prefix="/api", tags=["analyses"])
STATUSES = ("pending", "to_verify", "confirmed", "rejected")


def det_out(d: Detection, user: User, doc) -> dict:
    see = can_see_values(user, doc, d.category.sensitivity)
    return {"id": d.id, "category": d.category.code, "value": d.value if see else report.mask(d.value),
            "masked": not see, "context": d.context if see else None, "page": d.page, "start": d.start, "end": d.end,
            "score": d.score, "source": d.source, "origin": d.origin, "status": d.status,
            "has_bbox": bool(d.bboxes)}


@router.get("/categories")
def categories(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"code": c.code, "name_fr": c.name_fr, "name_en": c.name_en, "desc_fr": c.desc_fr, "desc_en": c.desc_en,
             "threshold": c.threshold, "active": c.active, "sensitivity": c.sensitivity}
            for c in db.scalars(select(Category).order_by(Category.id)).all()]


@router.get("/analyses/{aid}")
def get_one(aid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = get_analysis(db, user, aid)
    summary: dict = {}
    for code, status, n in db.execute(select(Category.code, Detection.status, func.count()).join(
            Detection, Detection.category_id == Category.id).where(Detection.analysis_id == aid)
            .group_by(Category.code, Detection.status)):
        summary.setdefault(code, dict.fromkeys(STATUSES, 0))[status] = n
    return {"id": a.id, "document_id": a.document_id, "document_name": a.document.original_name,
            "document_kind": a.document.kind, "status": a.status, "language": a.language, "error_code": a.error_code,
            "pages_total": a.pages_total, "pages_done": a.pages_done, "engine_version": a.engine_version,
            "started_at": iso(a.started_at), "finished_at": iso(a.finished_at), "summary": summary,
            "can_write": user.role != "reader" and (a.document.owner_id == user.id or user.role == "admin"),
            "pages": [{"page": e.page, "method": e.method, "quality": e.quality} for e in a.extractions]}


@router.get("/analyses/{aid}/detections")
def list_detections(aid: int, category: str = "", status: str = "", page: int = 0, min_score: float = 0.0,
                    q: str = Query("", max_length=100), user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = get_analysis(db, user, aid)
    stmt = select(Detection).where(Detection.analysis_id == aid).order_by(Detection.page, Detection.start)
    if category:
        stmt = stmt.join(Category).where(Category.code == category)
    if status:
        stmt = stmt.where(Detection.status == status)
    if page:
        stmt = stmt.where(Detection.page == page)
    if min_score:
        stmt = stmt.where(Detection.score >= min_score)
    rows = [det_out(d, user, a.document) for d in db.scalars(stmt).all()]
    if q:  # recherche limitée aux valeurs visibles par l'utilisateur
        rows = [r for r in rows if not r["masked"] and q.lower() in r["value"].lower()]
    return rows


@router.get("/analyses/{aid}/pages/{page}")
def page_view(aid: int, page: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = get_analysis(db, user, aid)
    ex = next((e for e in a.extractions if e.page == page), None)
    if not ex:
        raise HTTPException(404, "not_found")
    text, spans = ex.text, []
    dets = db.scalars(select(Detection).where(Detection.analysis_id == aid, Detection.page == page)
                      .order_by(Detection.start)).all()
    for d in dets:
        spans.append({"id": d.id, "start": d.start, "end": d.end, "category": d.category.code, "status": d.status})
        if not can_see_values(user, a.document, d.category.sensitivity):
            text = text[:d.start] + "•" * (d.end - d.start) + text[d.end:]  # même longueur : offsets conservés
    return {"page": page, "text": text, "method": ex.method, "quality": ex.quality, "spans": spans}


@router.patch("/detections/{did}")
def review(did: int, body: ReviewIn, user: User = Depends(require("admin", "analyst")), db: Session = Depends(get_db)):
    d = db.get(Detection, did)
    if not d:
        raise HTTPException(404, "not_found")
    a = get_analysis(db, user, d.analysis_id, write=True)
    if body.decision == "confirm":
        d.status = "confirmed"
    elif body.decision == "reject":
        d.status = "rejected"
    elif body.decision == "reopen":
        d.status = "pending"
    else:
        cat = db.scalar(select(Category).where(Category.code == (body.category or "")))
        if not cat:
            raise HTTPException(422, "unknown_category")
        d.category_id, d.status = cat.id, "confirmed"
    db.add(Validation(detection_id=d.id, user_id=user.id, decision=body.decision, comment=body.comment.strip()))
    db.commit()
    db.refresh(d)
    audit(db, user.id, f"review_{body.decision}", "detection", d.id)
    return det_out(d, user, a.document)


@router.get("/detections/{did}/history")
def history(did: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    d = db.get(Detection, did)
    if not d:
        raise HTTPException(404, "not_found")
    get_analysis(db, user, d.analysis_id)
    return [{"decision": v.decision, "user": v.user.display_name, "comment": v.comment, "at": iso(v.created_at)}
            for v in d.validations]


@router.post("/analyses/{aid}/detections")
def add_manual(aid: int, body: ManualDetectionIn, user: User = Depends(require("admin", "analyst")),
               db: Session = Depends(get_db)):
    a = get_analysis(db, user, aid, write=True)
    cat = db.scalar(select(Category).where(Category.code == body.category))
    ex = next((e for e in a.extractions if e.page == body.page), None)
    if not cat or not ex:
        raise HTTPException(422, "unknown_category" if not cat else "not_found")
    boxes = json.loads(ex.boxes) if ex.boxes else []
    created, pos = [], ex.text.find(body.value)
    while pos != -1 and len(created) < 50:
        end = pos + len(body.value)
        bb = boxes_for_span(boxes, pos, end) if boxes else []
        det = Detection(analysis_id=aid, category_id=cat.id, value=body.value, start=pos, end=end, page=body.page,
                        score=1.0, source="manual", origin="ocr" if ex.method.startswith("ocr") else "native",
                        status="confirmed", bboxes=json.dumps(bb) if bb else None,
                        context=ex.text[max(0, pos - 45):pos] + "⟦" + body.value + "⟧" + ex.text[end:end + 45])
        db.add(det)
        db.flush()
        db.add(Validation(detection_id=det.id, user_id=user.id, decision="manual_add"))
        created.append(det)
        pos = ex.text.find(body.value, end)
    if not created:
        raise HTTPException(404, "value_not_found")
    db.commit()
    audit(db, user.id, "manual_add", "analysis", aid)
    return [det_out(d, user, a.document) for d in created]


# ---------------- exports ----------------
def _exp_out(e: Export) -> dict:
    return {"id": e.id, "type": e.type, "filename": e.filename, "created_at": iso(e.created_at),
            "expires_at": iso(e.expires_at)}


@router.get("/analyses/{aid}/exports")
def list_exports(aid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = get_analysis(db, user, aid)
    return [_exp_out(e) for e in sorted(a.exports, key=lambda x: -x.id)]


@router.post("/analyses/{aid}/exports")
def create_export(aid: int, body: ExportIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = get_analysis(db, user, aid, write=(body.type == "redacted"))
    if body.type == "redacted" and user.role == "reader":
        raise HTTPException(403, "forbidden")
    if a.status not in ("done", "partial"):
        raise HTTPException(409, "analysis_not_ready")
    doc = a.document
    dets = db.scalars(select(Detection).where(Detection.analysis_id == aid).order_by(Detection.page, Detection.start)).all()
    base = doc.original_name.rsplit(".", 1)[0][:80]
    unreviewed = sum(1 for d in dets if d.status in ("pending", "to_verify"))
    if body.type == "redacted":
        sel = [{"value": d.value, "page": d.page, "start": d.start, "end": d.end,
                "bboxes": json.loads(d.bboxes) if d.bboxes else []} for d in dets if d.status == "confirmed"]
        if not sel:
            raise HTTPException(409, "no_confirmed_detections")  # règle de validation : rien n'est masqué sans confirmation
        data, ext = redactor.redact(doc.kind, files.load_decrypted(doc.stored_name), sel, body.lang)
        filename, mime = f"{base}_redacted.{ext}", {"pdf": "application/pdf", "txt": "text/plain; charset=utf-8",
                                                       "png": "image/png", "jpg": "image/jpeg"}.get(
            ext, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    else:
        rows = [{"category": d.category.code, "page": d.page, "score": d.score, "source": d.source, "status": d.status,
                 "value": d.value} for d in dets]
        if body.type == "report_csv":
            data, filename, mime = report.build_csv(rows, body.lang), f"{base}_report.csv", "text/csv; charset=utf-8"
        else:
            meta = {"name": doc.original_name, "date": (a.finished_at or a.created_at).strftime("%Y-%m-%d %H:%M UTC"),
                    "engine": a.engine_version, "language": a.language, "size": doc.size, "sha": doc.sha256}
            pages = [{"page": e.page, "method": e.method, "quality": e.quality} for e in a.extractions]
            data, filename, mime = report.build_pdf(meta, rows, pages, body.lang), f"{base}_report.pdf", "application/pdf"
    days = get_setting(db, "retention_days")
    ex = Export(analysis_id=aid, type=body.type, filename=filename, storage_name=files.save_encrypted(data), mime=mime,
                creator_id=user.id, expires_at=now() + timedelta(days=days) if days else None)
    db.add(ex)
    db.commit()
    audit(db, user.id, f"export_{body.type}", "export", ex.id)
    return {**_exp_out(ex), "unreviewed": unreviewed}


@router.get("/exports/{eid}/download")
def download(eid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    e = db.get(Export, eid)
    if not e:
        raise HTTPException(404, "not_found")
    get_analysis(db, user, e.analysis_id)
    audit(db, user.id, "download", "export", e.id)
    safe = e.filename.replace('"', "").replace("\r", "").replace("\n", "")
    return Response(files.load_decrypted(e.storage_name), media_type=e.mime,
                    headers={"Content-Disposition": f'attachment; filename="{safe}"', "Cache-Control": "no-store"})
