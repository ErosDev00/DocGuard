"""Règles de détection structurées (regex + validateurs) — bilingue FR/EN.

Chaque règle : (nom, catégorie, motif, score de base, groupe capturé, validateur)
Le validateur renvoie un score (0 = rejeter) ou None pour conserver le score de base.
"""
import regex as re

NAME = r"[A-ZÀ-ÝÇ][\p{L}'’\-]+(?:[ \t]+[A-ZÀ-ÝÇ][\p{L}'’\-]+){0,3}"
MONTHS = (r"(?i:janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|septembre|octobre|novembre|décembre|"
          r"decembre|january|february|march|april|may|june|july|august|september|october|november|december)")
DATE = (r"(?:\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}|\d{1,2}(?:er)?\s+(?:" + MONTHS + r")\s+\d{4}|(?:" + MONTHS + r")\s+\d{1,2},?\s+\d{4})")
SEP = r"[ \t]*(?:n°|no\.?|number|#)?[ \t]*[:\-]?[ \t]*"
SEPC = r"[ \t]*[:\-][ \t]*"  # séparateur avec « : » obligatoire, sans saut de ligne


# ---------- validateurs ----------
def luhn(num: str) -> bool:
    digits = [int(c) for c in re.sub(r"\D", "", num)]
    if not 13 <= len(digits) <= 19:
        return False
    s = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2:
            d *= 2
            d = d - 9 if d > 9 else d
        s += d
    return s % 10 == 0


def iban_valid(iban: str) -> bool:
    s = re.sub(r"\s", "", iban).upper()
    if not 15 <= len(s) <= 34:
        return False
    r = s[4:] + s[:4]
    n = "".join(str(int(c, 36)) for c in r)
    return int(n) % 97 == 1


def v_iban(v):
    return 0.98 if iban_valid(v) else 0.45


def v_card(v):
    return 0.95 if luhn(v) else 0


def v_phone(v):
    n = len(re.sub(r"\D", "", v))
    return None if 8 <= n <= 15 else 0


def v_nir(v):
    d = re.sub(r"\s", "", v)
    if len(d) == 15 and d.isdigit():
        return 0.97 if 97 - int(d[:13]) % 97 == int(d[13:]) else 0.5
    return 0.8


def v_has_digit(v):
    return None if re.search(r"\d", v) else 0


def v_date(v):
    return None


# ---------- règles ----------
RULES = [
    # Coordonnées
    ("email", "contact", r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}", 0.97, 0, None),
    ("phone_fr", "contact", r"(?<![\d])(?:(?:\+|00)33[\s.]?\(?0?\)?|0)[1-9](?:[\s.\-]?\d{2}){4}(?!\d)", 0.92, 0, v_phone),
    ("phone_intl", "contact", r"(?<![\d\w])\+\d{1,3}[\s.\-]?\(?\d{1,4}\)?(?:[\s.\-]?\d{2,4}){2,4}(?!\d)", 0.88, 0, v_phone),
    ("address_fr", "contact",
     r"\b\d{1,4}(?:[ \t]?(?:bis|ter))?,?[ \t]+(?:rue|avenue|av\.|boulevard|bd|chemin|impasse|allée|place|route|quai|cours|square)[ \t]+"
     r"[\p{L}'’\-]+(?:[ \t]+[\p{L}'’\-]+){0,2}", 0.85, 0, None),
    ("address_en", "contact",
     r"\b\d{1,5}[ \t]+(?:[A-Z][a-z]+[ \t]){1,3}(?:Street|St\.?|Avenue|Ave\.?|Road|Rd\.?|Boulevard|Blvd\.?|Lane|Ln\.?|Drive|Dr\.?|Way)\b",
     0.85, 0, None),
    ("postal_city", "contact", r"(?<!\d)\d{5}[ \t]+[A-ZÀ-Ý][\p{L}\-]+(?:[ \-][A-ZÀ-Ý][\p{L}\-]+)?", 0.6, 0, None),
    # Identité
    ("dob", "identity",
     rf"(?i:né(?:e)?\s+le|date\s+de\s+naissance|date\s+of\s+birth|DOB|born(?:\s+on)?){SEP}({DATE})", 0.95, 1, None),
    ("name_label", "identity",
     rf"(?i:nom\s+et\s+prénom|nom|prénom|name|full\s+name|surname|first\s+name|last\s+name|client|patient|titulaire|holder|"
     rf"employé|employee|candidat|candidate){SEPC}({NAME})", 0.86, 1, None),
    ("name_title", "identity",
     rf"\b(?:M\.|Mme|Mlle|Monsieur|Madame|Mr\.?|Mrs\.?|Ms\.?|Miss|Dr\.?|Docteur|Pr\.?|Maître|Me)\s+({NAME})", 0.8, 1, None),
    # Identifiants officiels
    ("nir", "official_id", r"(?<!\d)[12]\s?\d{2}\s?(?:0[1-9]|1[0-2])\s?\d{2}\s?\d{3}\s?\d{3}(?:\s?\d{2})?(?!\d)", 0.8, 0, v_nir),
    ("ssn_us", "official_id", r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)", 0.85, 0, None),
    ("official_label", "official_id",
     rf"(?i:passeport|passport|CNI|carte\s+d['’]identité|ID\s*card|identity\s+card|numéro\s+de\s+pièce|permis\s+de\s+conduire|"
     rf"driver'?s?\s+licen[sc]e|SIREN|SIRET|NIF|tax\s+id|sécurité\s+sociale|social\s+security(?:\s+number)?){SEP}"
     rf"([A-Z0-9][A-Z0-9 \-]{{5,18}}[A-Z0-9])", 0.88, 1, v_has_digit),
    # Financier
    ("iban", "financial", r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){2,7}(?:\s?[A-Z0-9]{1,4})?\b", 0.98, 0, v_iban),
    ("card", "financial", r"(?<![\d])(?:\d[ \-]?){13,19}(?!\d)", 0.95, 0, v_card),
    ("bic", "financial", rf"(?i:BIC|SWIFT){SEP}([A-Z]{{6}}[A-Z0-9]{{2}}(?:[A-Z0-9]{{3}})?)\b", 0.9, 1, None),
    ("account_label", "financial",
     rf"(?i:numéro\s+de\s+compte|n°\s+de\s+compte|compte|account(?:\s+number)?|RIB|référence\s+de\s+paiement|"
     rf"payment\s+reference){SEP}([A-Z0-9][A-Z0-9 \-]{{5,30}}[A-Z0-9])", 0.8, 1, v_has_digit),
    # Professionnel
    ("employee_id", "professional",
     rf"(?i:matricule|employee\s+(?:id|number)|badge|identifiant\s+interne|internal\s+id){SEP}([A-Z0-9][A-Z0-9\-_/]{{2,20}})",
     0.86, 1, v_has_digit),
    ("signature", "professional",
     rf"(?i:signé\s+par|signed\s+by|cordialement|best\s+regards|sincerely)[,:]?\s+({NAME})", 0.65, 1, None),
    ("org_suffix", "professional",
     r"\b[A-ZÀ-Ý][\p{L}&'’\-]+(?:[ \t]+[A-ZÀ-Ý][\p{L}&'’\-]+){0,3}[ \t]+(?:SARL|SAS|SASU|SA|EURL|GmbH|Inc\.?|Ltd\.?|LLC|Corp\.?)(?=[\s.,;)]|$)",
     0.72, 0, None),
    # Médical
    ("medical_ctx", "medical",
     r"(?i:diagnostic|diagnosis|diagnosed\s+with|atteint(?:e)?\s+d['eu]\s*|souffre\s+d['eu]s?\s*|suffers\s+from|sous\s+traitement|"
     r"under\s+treatment|traité(?:e)?\s+par|prescribed|prescrit)[ \t]*:?[ \t]*([\p{L}][\p{L}\-']{2,}(?:[ \t][\p{L}\-']{2,}){0,3})", 0.82, 1, None),
    ("medical_term", "medical",
     r"\b(?i:chimiothérapie|chemotherapy|diabète|diabetes|cancer|VIH|HIV|hépatite|hepatitis|dépression|depression|asthme|"
     r"asthma|insuline|insulin|hypertension|épilepsie|epilepsy|tumeur|tumou?r|schizophrénie|schizophrenia|ordonnance)\b",
     0.62, 0, None),
    # Confidentiel
    ("confidential", "confidential",
     r"\b(?i:strictement\s+confidentiel|confidentiel(?:le)?|confidential|secret\s+(?:défense|interne)|usage\s+interne|"
     r"internal\s+use\s+only|ne\s+pas\s+diffuser|do\s+not\s+distribute|diffusion\s+restreinte)\b", 0.88, 0, None),
]

_COMPILED = [(n, c, re.compile(p), s, g, v) for n, c, p, s, g, v in RULES]


def run_rules(text: str):
    """Renvoie des tuples (category, start, end, score, source)."""
    out = []
    for name, cat, rx, base, grp, validator in _COMPILED:
        for m in rx.finditer(text, timeout=5):
            s, e = m.span(grp)
            if s < 0:
                continue
            value = text[s:e].strip()
            e = s + len(text[s:e].rstrip())
            score = base
            if validator:
                r = validator(value)
                if r == 0:
                    continue
                if r is not None:
                    score = r
            out.append((cat, s, e, score, f"rule:{name}"))
    return out


def run_custom(text: str, custom):
    """custom: liste de (category_code, name, pattern, score)."""
    out = []
    for cat, name, pattern, score in custom:
        try:
            rx = re.compile(pattern)
            for m in rx.finditer(text, timeout=2):
                if m.end() > m.start():
                    out.append((cat, m.start(), m.end(), score, f"rule:custom:{name}"))
        except (re.error, TimeoutError):
            continue
    return out
