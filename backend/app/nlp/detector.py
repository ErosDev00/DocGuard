"""Pipeline de détection : règles + NER, fusion des chevauchements, scoring."""
from dataclasses import dataclass, field

from .ner import detect_language, run_ner
from .rules import run_custom, run_rules


@dataclass
class Hit:
    category: str
    start: int
    end: int
    score: float
    source: str
    value: str = ""
    context: str = ""
    extra: dict = field(default_factory=dict)


def _overlap(a: Hit, b: Hit) -> int:
    return max(0, min(a.end, b.end) - max(a.start, b.start))


def fuse(hits: list[Hit]) -> list[Hit]:
    """Fusion : on garde en priorité le score le plus élevé, puis le span le plus long.
    Si deux méthodes différentes s'accordent sur la même catégorie, le score est renforcé."""
    kept: list[Hit] = []
    for h in sorted(hits, key=lambda x: (-x.score, -(x.end - x.start), x.start)):
        clash = [k for k in kept if _overlap(k, h)]
        if not clash:
            kept.append(h)
            continue
        k = clash[0]
        same_cat = k.category == h.category
        src_k, src_h = k.source.split(":")[0], h.source.split(":")[0]
        if same_cat and src_k != src_h and _overlap(k, h) >= 0.5 * min(k.end - k.start, h.end - h.start):
            k.score = min(0.99, k.score + 0.05)
            if h.source not in k.source:
                k.source += "+" + h.source.split(":")[0]
    return sorted(kept, key=lambda x: x.start)


def detect(text: str, lang: str | None = None, active: dict | None = None, custom: list | None = None) -> list[Hit]:
    """active : {code: seuil} des catégories actives (None = toutes)."""
    lang = lang or detect_language(text)
    raw = run_rules(text) + run_ner(text, lang) + (run_custom(text, custom) if custom else [])
    hits = [Hit(c, s, e, sc, src) for c, s, e, sc, src in raw if active is None or c in active]
    hits = fuse(hits)
    for h in hits:
        h.value = text[h.start:h.end]
        h.context = text[max(0, h.start - 45):h.start] + "⟦" + h.value + "⟧" + text[h.end:h.end + 45]
        h.context = h.context.replace("\n", " ")
    return hits
