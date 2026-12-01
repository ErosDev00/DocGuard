"""Orchestrateur : extraction -> détection -> fusion -> enregistrement (exécuté en tâche de fond)."""
import json
import logging
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select

from ..core.config import settings
from ..core.database import SessionLocal
from ..models import Analysis, Category, CustomRule, Detection, Document, Extraction, now
from ..nlp.detector import detect
from ..nlp.ner import detect_language
from ..ocr import engine
from . import files
from .core import audit, get_setting

log = logging.getLogger("docguard.pipeline")
executor = ThreadPoolExecutor(max_workers=settings.analysis_workers, thread_name_prefix="analysis")


def submit(analysis_id: int) -> None:
    executor.submit(run_analysis, analysis_id)


def run_analysis(analysis_id: int) -> None:
    db = SessionLocal()
    try:
        a = db.get(Analysis, analysis_id)
        doc = db.get(Document, a.document_id)
        a.status, a.started_at, a.engine_version = "running", now(), settings.engine_version
        doc.status = "processing"
        db.commit()

        data = files.load_decrypted(doc.stored_name)
        a.pages_total = min(engine.page_count(doc.kind, data), settings.max_pages)
        db.commit()

        cats = {c.code: c for c in db.scalars(select(Category)).all()}
        active = {code: c.threshold for code, c in cats.items() if c.active}
        custom = [(cats_by_id(cats, r.category_id), r.name, r.pattern, r.score)
                  for r in db.scalars(select(CustomRule).where(CustomRule.active == True)).all()]  # noqa: E712
        custom = [c for c in custom if c[0] in active]
        min_q = get_setting(db, "ocr_min_quality")
        partial, lang_votes = False, []

        for pt in engine.extract(doc.kind, data, get_setting(db, "ocr_langs"), settings.max_pages):
            lang = detect_language(pt.text) if pt.text.strip() else "fr"
            lang_votes.append(lang)
            db.add(Extraction(analysis_id=a.id, page=pt.page, text=pt.text, method=pt.method,
                              quality=pt.quality, boxes=json.dumps(pt.boxes) if pt.boxes else None))
            if pt.method == "ocr_unavailable" or (pt.method == "ocr" and (pt.quality or 0) < min_q):
                partial = True
            origin = "ocr" if pt.method.startswith("ocr") else "native"
            for h in detect(pt.text, lang, active, custom):
                cat = cats[h.category]
                bboxes = engine.boxes_for_span(pt.boxes, h.start, h.end) if pt.boxes else []
                db.add(Detection(analysis_id=a.id, category_id=cat.id, value=h.value, context=h.context,
                                 start=h.start, end=h.end, page=pt.page, score=round(h.score, 3),
                                 source=h.source, origin=origin,
                                 status="pending" if h.score >= cat.threshold else "to_verify",
                                 bboxes=json.dumps(bboxes) if bboxes else None))
            a.pages_done = pt.page
            db.commit()

        a.language = max(set(lang_votes), key=lang_votes.count) if lang_votes else ""
        a.status = "partial" if partial else "done"
        a.finished_at = now()
        doc.status = "analyzed"
        db.commit()
        audit(db, a.created_by, "analysis_done", "analysis", a.id, a.status)
    except Exception as exc:  # aucune donnée sensible dans le journal : type d'erreur seulement
        log.error("analysis %s failed: %s", analysis_id, type(exc).__name__)
        db.rollback()
        a = db.get(Analysis, analysis_id)
        if a:
            a.status, a.error_code, a.finished_at = "error", "analysis_failed", now()
            d = db.get(Document, a.document_id)
            if d:
                d.status = "error"
            db.commit()
            audit(db, a.created_by, "analysis_failed", "analysis", a.id, "error")
    finally:
        db.close()


def cats_by_id(cats: dict, cid: int) -> str:
    return next((c.code for c in cats.values() if c.id == cid), "")
