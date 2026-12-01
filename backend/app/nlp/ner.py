"""Reconnaissance d'entités nommées : spaCy si disponible, sinon heuristique par lexique."""
import logging

import regex as re

log = logging.getLogger("docguard.ner")
_MODELS = {"fr": "fr_core_news_sm", "en": "en_core_web_sm"}
_cache: dict = {}

FR_STOP = {"le", "la", "les", "de", "des", "du", "un", "une", "et", "est", "que", "pour", "dans", "sur", "avec", "au", "par", "ce", "ces"}
EN_STOP = {"the", "of", "and", "is", "that", "for", "in", "on", "with", "to", "a", "an", "by", "this", "are", "was"}

FIRST_NAMES = set("""jean pierre paul jacques michel andré philippe louis alain françois bernard marc nicolas thomas julien antoine
maxime alexandre lucas hugo léo gabriel arthur théo mohamed ahmed karim youssef ibrahim omar moussa amadou kofi
marie nathalie isabelle sylvie catherine françoise anne sophie camille julie laura emma léa chloé inès sarah fatima aïcha
mariam awa claire céline véronique christine monique john james robert michael william david richard joseph charles
mary patricia jennifer linda elizabeth barbara susan jessica karen emily olivia daniel matthew andrew""".split())

_NAME_RX = re.compile(r"\b([A-ZÀ-ÝÇ][\p{L}'’\-]+)((?:[ \t]+(?:[A-ZÀ-ÝÇ][\p{L}'’\-]+|[A-ZÀ-ÝÇ]{2,})){1,2})\b")


def detect_language(text: str) -> str:
    words = re.findall(r"\p{L}+", text.lower()[:20000])
    fr = sum(w in FR_STOP for w in words)
    en = sum(w in EN_STOP for w in words)
    return "fr" if fr >= en else "en"


def _load(lang: str):
    if lang in _cache:
        return _cache[lang]
    nlp = None
    try:
        import spacy  # optionnel
        nlp = spacy.load(_MODELS[lang], disable=["lemmatizer", "tagger", "parser"])
        nlp.max_length = 2_000_000
    except Exception:  # spaCy ou modèle absent : repli heuristique
        log.info("Modèle spaCy %s indisponible : repli heuristique.", lang)
    _cache[lang] = nlp
    return nlp


def engine_name(lang: str) -> str:
    return "spacy" if _load(lang) else "heuristic"


def run_ner(text: str, lang: str):
    """Renvoie des tuples (category, start, end, score, source)."""
    nlp = _load(lang)
    out = []
    if nlp is not None:
        for ent in nlp(text[:1_000_000]).ents:
            if ent.label_ in ("PER", "PERSON"):
                out.append(("identity", ent.start_char, ent.end_char, 0.7, "model:spacy"))
            elif ent.label_ == "ORG":
                out.append(("professional", ent.start_char, ent.end_char, 0.6, "model:spacy"))
            elif ent.label_ in ("LOC", "GPE"):
                out.append(("contact", ent.start_char, ent.end_char, 0.5, "model:spacy"))
        return out
    # repli : prénom connu suivi de 1-2 mots capitalisés (ou nom en MAJUSCULES)
    for m in _NAME_RX.finditer(text):
        if m.group(1).lower() in FIRST_NAMES:
            out.append(("identity", m.start(), m.end(), 0.62, "heuristic"))
    return out
