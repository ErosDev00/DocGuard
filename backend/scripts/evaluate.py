"""Évaluation du moteur de détection sur un petit corpus annoté (précision / rappel / F1 par catégorie).

Usage :  cd backend && python scripts/evaluate.py
Le corpus ci-dessous est SYNTHÉTIQUE et volontairement petit : il sert de garde-fou de non-régression,
pas de mesure représentative. Pour une évaluation sérieuse, ajoutez vos propres documents annotés.
"""
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.nlp.detector import detect  # noqa: E402

CORPUS = [
    ("Nom : Claire Fontaine, née le 03/07/1991. Email : claire.fontaine@mail.fr, tél 07 98 76 54 32.",
     [("identity", "Claire Fontaine"), ("identity", "03/07/1991"), ("contact", "claire.fontaine@mail.fr"), ("contact", "07 98 76 54 32")]),
    ("Virement sur IBAN FR76 3000 6000 0112 3456 7890 189, carte 4111 1111 1111 1111.",
     [("financial", "FR76 3000 6000 0112 3456 7890 189"), ("financial", "4111 1111 1111 1111")]),
    ("Patient : Louis Garnier. Diagnostic : asthme sévère. Document confidentiel.",
     [("identity", "Louis Garnier"), ("medical", "asthme sévère"), ("confidential", "confidentiel")]),
    ("Full name: Emma Wilson. Date of birth: June 12, 1985. Lives at 42 Oak Street. Email emma.w@corp.com",
     [("identity", "Emma Wilson"), ("identity", "June 12, 1985"), ("contact", "42 Oak Street"), ("contact", "emma.w@corp.com")]),
    ("Matricule : EMP-1029. Passeport n° 15AB12345. Dr Paul Renaud a signé.",
     [("professional", "EMP-1029"), ("official_id", "15AB12345"), ("identity", "Paul Renaud")]),
    ("Le rapport trimestriel présente les résultats de la région nord. Commande 1234 5678 9012 3456.", []),
    ("The meeting is scheduled for next Tuesday in the main conference room.", []),
]


def main() -> None:
    tp, fp, fn = defaultdict(int), defaultdict(int), defaultdict(int)
    for text, expected in CORPUS:
        got = {(h.category, h.value) for h in detect(text)}
        exp = set(expected)
        for k in got & exp:
            tp[k[0]] += 1
        for k in got - exp:
            fp[k[0]] += 1
            print("  faux positif :", k)
        for k in exp - got:
            fn[k[0]] += 1
            print("  manqué       :", k)
    print(f"\n{'catégorie':14} {'P':>6} {'R':>6} {'F1':>6}  (n attendu)")
    T = F = N = 0
    for c in sorted(set(tp) | set(fp) | set(fn)):
        p = tp[c] / (tp[c] + fp[c]) if tp[c] + fp[c] else 0
        r = tp[c] / (tp[c] + fn[c]) if tp[c] + fn[c] else 0
        f = 2 * p * r / (p + r) if p + r else 0
        print(f"{c:14} {p:6.2f} {r:6.2f} {f:6.2f}  ({tp[c] + fn[c]})")
        T, F, N = T + tp[c], F + fp[c], N + fn[c]
    p, r = T / (T + F) if T + F else 0, T / (T + N) if T + N else 0
    print(f"{'GLOBAL':14} {p:6.2f} {r:6.2f} {(2*p*r/(p+r) if p+r else 0):6.2f}")


if __name__ == "__main__":
    main()
