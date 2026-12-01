"""Extraction de texte : native (PDF/DOCX/TXT) ou OCR Tesseract (images, pages scannées)."""
import io
import json
from dataclasses import dataclass, field

import pymupdf
from PIL import Image, ImageOps

try:
    import pytesseract
except Exception:  # pragma: no cover
    pytesseract = None

OCR_ZOOM = 2.5  # ~180 dpi pour les pages PDF scannées


@dataclass
class PageText:
    page: int
    text: str
    method: str                      # native | ocr | ocr_unavailable
    quality: float | None = None     # confiance OCR moyenne (0-100)
    boxes: list = field(default_factory=list)  # [[start, end, x0, y0, x1, y1], ...]


def ocr_available() -> bool:
    try:
        return pytesseract is not None and bool(pytesseract.get_tesseract_version())
    except Exception:
        return False


def ocr_langs(wanted: str) -> str:
    """Ne garde que les langues Tesseract réellement installées."""
    try:
        have = set(pytesseract.get_languages(config=""))
    except Exception:
        return "eng"
    langs = [l for l in wanted.split("+") if l in have]
    return "+".join(langs) or ("eng" if "eng" in have else next(iter(have), "eng"))


def build_text(words: list[tuple]) -> tuple[str, list]:
    """words : (texte, x0, y0, x1, y1, clé_ligne) dans l'ordre de lecture -> texte + boîtes."""
    parts, boxes, pos, last = [], [], 0, None
    for w, x0, y0, x1, y1, key in words:
        if not w.strip():
            continue
        if last is not None:
            sep = "\n" if key != last else " "
            parts.append(sep)
            pos += 1
        parts.append(w)
        boxes.append([pos, pos + len(w), round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1)])
        pos += len(w)
        last = key
    return "".join(parts), boxes


def _ocr_image(img: Image.Image, langs: str, scale: float = 1.0):
    """OCR d'une image PIL. Les boîtes sont divisées par `scale` pour revenir au repère d'origine."""
    data = pytesseract.image_to_data(img, lang=langs, output_type=pytesseract.Output.DICT,
                                     config="--psm 3")
    words, confs = [], []
    for i, w in enumerate(data["text"]):
        try:
            conf = float(data["conf"][i])
        except ValueError:
            conf = -1
        if not w.strip() or conf < 0:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        x, y, ww, hh = (data[k][i] / scale for k in ("left", "top", "width", "height"))
        words.append((w, x, y, x + ww, y + hh, key))
        confs.append(conf)
    text, boxes = build_text(words)
    return text, boxes, (sum(confs) / len(confs) if confs else 0.0)


def preprocess(img: Image.Image) -> tuple[Image.Image, float]:
    """Niveaux de gris + contraste automatique ; agrandit les petites images."""
    img = ImageOps.exif_transpose(img).convert("L")
    img = ImageOps.autocontrast(img)
    scale = 1.0
    if img.width < 1200:
        scale = 2.0
        img = img.resize((int(img.width * scale), int(img.height * scale)), Image.LANCZOS)
    return img, scale


def extract_pdf(data: bytes, langs: str, max_pages: int):
    doc = pymupdf.open(stream=data, filetype="pdf")
    total = min(doc.page_count, max_pages)
    ocr_ok = ocr_available()
    for i in range(total):
        page = doc[i]
        words = [(w[4], w[0], w[1], w[2], w[3], (w[5], w[6])) for w in page.get_text("words", sort=True)]
        text, boxes = build_text(words)
        if len(text.strip()) >= 25:
            yield PageText(i + 1, text, "native", None, boxes)
            continue
        if not ocr_ok:
            yield PageText(i + 1, text, "ocr_unavailable", 0.0, boxes)
            continue
        pix = page.get_pixmap(matrix=pymupdf.Matrix(OCR_ZOOM, OCR_ZOOM), colorspace=pymupdf.csGRAY)
        img = Image.open(io.BytesIO(pix.tobytes("png")))
        t, b, q = _ocr_image(img, langs, OCR_ZOOM)
        yield PageText(i + 1, t, "ocr", q, b)


def extract_image(data: bytes, langs: str):
    img = Image.open(io.BytesIO(data))
    if not ocr_available():
        yield PageText(1, "", "ocr_unavailable", 0.0)
        return
    img, scale = preprocess(img)
    t, b, q = _ocr_image(img, langs, scale)
    yield PageText(1, t, "ocr", q, b)


def docx_paragraphs(doc):
    """Itère tous les paragraphes : corps, tableaux (récursif), en-têtes et pieds de page."""
    def walk(container):
        for p in container.paragraphs:
            yield p
        for t in getattr(container, "tables", []):
            for row in t.rows:
                for cell in row.cells:
                    yield from walk(cell)
    yield from walk(doc)
    for s in doc.sections:
        for part in (s.header, s.footer):
            yield from walk(part)


def extract_docx(data: bytes):
    import docx
    doc = docx.Document(io.BytesIO(data))
    seen, lines = set(), []
    for p in docx_paragraphs(doc):
        if id(p._p) in seen:
            continue
        seen.add(id(p._p))
        lines.append(p.text)
    yield PageText(1, "\n".join(lines), "native")


def extract_txt(data: bytes):
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    yield PageText(1, text, "native")


def extract(kind: str, data: bytes, wanted_langs: str, max_pages: int):
    langs = ocr_langs(wanted_langs) if ocr_available() else "eng"
    if kind == "pdf":
        return extract_pdf(data, langs, max_pages)
    if kind == "docx":
        return extract_docx(data)
    if kind == "txt":
        return extract_txt(data)
    return extract_image(data, langs)


def page_count(kind: str, data: bytes) -> int:
    if kind == "pdf":
        return pymupdf.open(stream=data, filetype="pdf").page_count
    return 1


def boxes_for_span(boxes: list, start: int, end: int):
    """Rectangles (un par mot) recouvrant [start, end[."""
    return [b[2:6] for b in boxes if b[0] < end and b[1] > start]
