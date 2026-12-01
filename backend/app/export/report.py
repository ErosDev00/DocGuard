"""Rapports d'analyse PDF et CSV (valeurs masquées, jamais en clair)."""
import csv
import io

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

T = {
    "fr": {"title": "Rapport d'analyse DocGuard", "doc": "Document", "date": "Date d'analyse", "engine": "Moteur",
           "lang": "Langue détectée", "size": "Taille (octets)", "hash": "Empreinte SHA-256",
           "summary": "Synthèse par catégorie", "cat": "Catégorie", "total": "Total", "pending": "À examiner",
           "to_verify": "À vérifier", "confirmed": "Confirmées", "rejected": "Rejetées", "pages": "Extraction par page",
           "page": "Page", "method": "Méthode", "quality": "Qualité OCR", "list": "Détections (valeurs masquées)",
           "score": "Score", "source": "Source", "status": "Statut", "value": "Valeur masquée",
           "disc": "Les scores sont des indicateurs, pas des probabilités garanties. Une détection automatique n'est pas "
                   "une preuve : une validation humaine est nécessaire avant toute diffusion ou décision.",
           "native": "texte natif", "ocr": "OCR", "ocr_unavailable": "OCR indisponible", "more": "… {n} lignes non affichées (voir le CSV)."},
    "en": {"title": "DocGuard analysis report", "doc": "Document", "date": "Analysis date", "engine": "Engine",
           "lang": "Detected language", "size": "Size (bytes)", "hash": "SHA-256 fingerprint",
           "summary": "Summary by category", "cat": "Category", "total": "Total", "pending": "To review",
           "to_verify": "To verify", "confirmed": "Confirmed", "rejected": "Rejected", "pages": "Extraction per page",
           "page": "Page", "method": "Method", "quality": "OCR quality", "list": "Detections (masked values)",
           "score": "Score", "source": "Source", "status": "Status", "value": "Masked value",
           "disc": "Scores are indicators, not guaranteed probabilities. An automatic detection is not proof: human "
                   "validation is required before any disclosure or decision.",
           "native": "native text", "ocr": "OCR", "ocr_unavailable": "OCR unavailable", "more": "… {n} more rows not shown (see CSV)."},
}
STATUS = {"fr": {"pending": "à examiner", "to_verify": "à vérifier", "confirmed": "confirmée", "rejected": "rejetée"},
          "en": {"pending": "to review", "to_verify": "to verify", "confirmed": "confirmed", "rejected": "rejected"}}


def mask(v: str) -> str:
    v = v.strip()
    if len(v) <= 3:
        return "•" * len(v)
    if len(v) < 8:
        return v[0] + "•" * (len(v) - 1)
    return v[0] + "•" * (len(v) - 2) + v[-1]


def _safe_csv(v) -> str:
    s = str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s  # anti-injection de formules


def build_csv(rows: list[dict], lang: str) -> bytes:
    t = T[lang]
    out = io.StringIO()
    w = csv.writer(out, delimiter=";")
    w.writerow([t["cat"], t["page"], t["score"], t["source"], t["status"], t["value"]])
    for r in rows:
        w.writerow([_safe_csv(r["category"]), r["page"], f"{r['score']:.2f}", _safe_csv(r["source"]),
                    STATUS[lang][r["status"]], _safe_csv(mask(r["value"]))])
    return ("\ufeff" + out.getvalue()).encode("utf-8")  # BOM : ouverture correcte dans Excel


def build_pdf(meta: dict, rows: list[dict], pages: list[dict], lang: str) -> bytes:
    t = T[lang]
    ss = getSampleStyleSheet()
    small = ParagraphStyle("s", parent=ss["Normal"], fontSize=8, leading=10)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.6 * cm, rightMargin=1.6 * cm, topMargin=1.5 * cm,
                            bottomMargin=1.5 * cm, title=t["title"], author="DocGuard")
    st = TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f3d5e")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                     ("FONTSIZE", (0, 0), (-1, -1), 8), ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                     ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")])])
    el = [Paragraph(t["title"], ss["Title"]), Spacer(1, 6)]
    info = [[t["doc"], meta["name"]], [t["date"], meta["date"]], [t["engine"], meta["engine"]],
            [t["lang"], meta["language"] or "-"], [t["size"], str(meta["size"])], [t["hash"], meta["sha"][:32] + "…"]]
    it = Table([[Paragraph(f"<b>{a}</b>", small), Paragraph(str(b).replace("&", "&amp;").replace("<", "&lt;"), small)]
                for a, b in info], colWidths=[4.5 * cm, 13 * cm])
    it.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey)]))
    el += [it, Spacer(1, 10), Paragraph(t["summary"], ss["Heading3"])]
    cats: dict = {}
    for r in rows:
        c = cats.setdefault(r["category"], dict.fromkeys(["pending", "to_verify", "confirmed", "rejected"], 0))
        c[r["status"]] += 1
    data = [[t["cat"], t["total"], t["pending"], t["to_verify"], t["confirmed"], t["rejected"]]]
    for name, c in sorted(cats.items()):
        data.append([name, sum(c.values()), c["pending"], c["to_verify"], c["confirmed"], c["rejected"]])
    tb = Table(data, repeatRows=1)
    tb.setStyle(st)
    el += [tb, Spacer(1, 10), Paragraph(t["pages"], ss["Heading3"])]
    pdata = [[t["page"], t["method"], t["quality"]]] + [
        [p["page"], t[p["method"]], "-" if p["quality"] is None else f"{p['quality']:.0f}%"] for p in pages[:60]]
    pt = Table(pdata, repeatRows=1)
    pt.setStyle(st)
    el += [pt, Spacer(1, 10), Paragraph(t["list"], ss["Heading3"])]
    ldata = [[t["cat"], t["page"], t["score"], t["source"], t["status"], t["value"]]]
    for r in rows[:500]:
        ldata.append([r["category"], r["page"], f"{r['score']:.2f}", Paragraph(r["source"], small),
                      STATUS[lang][r["status"]], Paragraph(mask(r["value"]).replace("&", "&amp;").replace("<", "&lt;"), small)])
    lt = Table(ldata, repeatRows=1, colWidths=[3.2 * cm, 1.3 * cm, 1.5 * cm, 4 * cm, 2.6 * cm, 4.6 * cm])
    lt.setStyle(st)
    el.append(lt)
    if len(rows) > 500:
        el.append(Paragraph(t["more"].format(n=len(rows) - 500), small))
    el += [Spacer(1, 12), Paragraph(t["disc"], small)]
    doc.build(el)
    return buf.getvalue()
