from app.nlp.detector import detect
from app.nlp.rules import iban_valid, luhn
from app.export.report import _safe_csv, mask


def cats(text):
    return {(h.category, h.value) for h in detect(text)}


def test_validators():
    assert iban_valid("FR76 3000 6000 0112 3456 7890 189")
    assert not iban_valid("FR76 3000 6000 0112 3456 7890 180")
    assert luhn("4111 1111 1111 1111") and not luhn("4111 1111 1111 1112")


def test_french_and_english():
    fr = cats("Nom : Marie Curie, email marie@lab.fr, tél 01 23 45 67 89, 5 rue Pasteur")
    assert ("identity", "Marie Curie") in fr and ("contact", "marie@lab.fr") in fr
    assert ("contact", "01 23 45 67 89") in fr
    en = cats("Full name: John Smith. Date of birth: March 4, 1990. Lives at 10 Downing Street. Passport no: X1234567")
    assert ("identity", "John Smith") in en and ("identity", "March 4, 1990") in en
    assert any(c == "official_id" for c, _ in en)


def test_invalid_card_ignored_and_no_false_positive():
    assert not any(c == "financial" for c, _ in cats("Numéro de commande 1234 5678 9012 3456"))
    assert detect("Le ciel est bleu et la mer est calme.") == []


def test_csv_injection_and_mask():
    assert _safe_csv("=1+1").startswith("'")
    assert mask("jean.dupont@example.com") != "jean.dupont@example.com" and mask("ab") == "••"


def test_no_match_across_lines():
    """Régression : un libellé en fin de ligne ne doit pas capturer le mot de la ligne suivante."""
    found = cats("Dossier client\nNom : Marie Lambert\nEmail : a@b.fr\n75011 Paris\nIBAN suivant")
    assert ("identity", "Marie Lambert") in found and ("identity", "Nom") not in found
    assert not any("IBAN" in v for _, v in found)
