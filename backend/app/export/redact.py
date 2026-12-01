"""Génération de copies expurgées. L'original n'est jamais modifié."""
import io

import pymupdf
from PIL import Image, ImageDraw, ImageOps

from ..ocr.engine import docx_paragraphs

MASK = "█████"


def redact_pdf(data: bytes, dets: list[dict]) -> bytes:
    doc = pymupdf.open(stream=data, filetype="pdf")
    for d in dets:
        page = doc[d["page"] - 1]
        rects = [pymupdf.Rect(*b) for b in d["bboxes"]] or page.search_for(d["value"])
        for r in rects:
            page.add_redact_annot(r + (-1, -1, 1, 1), fill=(0, 0, 0))
    for page in doc:
        page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS)
    doc.set_metadata({})
    return doc.tobytes(garbage=4, deflate=True)


def redact_image(data: bytes, dets: list[dict], kind: str) -> bytes:
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    draw = ImageDraw.Draw(img)
    for d in dets:
        for x0, y0, x1, y1 in d["bboxes"]:
            draw.rectangle([x0 - 2, y0 - 2, x1 + 2, y1 + 2], fill=(0, 0, 0))
    out = io.BytesIO()
    img.save(out, format="PNG" if kind == "png" else "JPEG", quality=92)  # EXIF non recopié
    return out.getvalue()


def redact_txt(data: bytes, dets: list[dict], lang: str) -> bytes:
    try:
        text, enc = data.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        text, enc = data.decode("latin-1"), "latin-1"
    label = "[MASQUÉ]" if lang == "fr" else "[REDACTED]"
    for d in sorted(dets, key=lambda x: -x["start"]):
        text = text[:d["start"]] + label + text[d["end"]:]
    return text.encode(enc)


def redact_docx(data: bytes, dets: list[dict]) -> bytes:
    import docx
    doc = docx.Document(io.BytesIO(data))
    values = sorted({d["value"] for d in dets if d["value"].strip()}, key=len, reverse=True)
    for p in docx_paragraphs(doc):
        if not any(v in p.text for v in values):
            continue
        done = False
        for run in p.runs:  # 1) au niveau des runs : conserve la mise en forme
            for v in values:
                if v in run.text:
                    run.text = run.text.replace(v, MASK)
                    done = True
        if any(v in p.text for v in values):  # 2) valeur à cheval sur plusieurs runs
            full = p.text
            for v in values:
                full = full.replace(v, MASK)
            for i, run in enumerate(p.runs):
                run.text = full if i == 0 else ""
    doc.core_properties.author = ""
    doc.core_properties.last_modified_by = ""
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def redact(kind: str, data: bytes, dets: list[dict], lang: str = "fr") -> tuple[bytes, str]:
    """Renvoie (octets, extension)."""
    if kind == "pdf":
        return redact_pdf(data, dets), "pdf"
    if kind == "docx":
        return redact_docx(data, dets), "docx"
    if kind == "txt":
        return redact_txt(data, dets, lang), "txt"
    return redact_image(data, dets, kind), ("png" if kind == "png" else "jpg")
