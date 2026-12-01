"""Initialisation : catégories par défaut, administrateur initial."""
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import settings
from ..core.security import hash_password
from ..models import Category, User

log = logging.getLogger("docguard.seed")

CATEGORIES = [  # code, nom FR, nom EN, description FR, description EN, seuil, sensibilité
    ("identity", "Identité", "Identity", "Nom, prénom, date de naissance", "Name, first name, date of birth", 0.7, 2),
    ("contact", "Coordonnées", "Contact details", "Adresse, téléphone, courriel", "Address, phone, email", 0.7, 2),
    ("official_id", "Identifiants officiels", "Official identifiers", "Numéro de pièce, sécurité sociale, référence administrative",
     "ID / passport number, social security, administrative reference", 0.7, 3),
    ("financial", "Données financières", "Financial data", "IBAN, carte bancaire, compte, référence de paiement",
     "IBAN, bank card, account, payment reference", 0.7, 3),
    ("professional", "Données professionnelles", "Professional data", "Matricule, identifiant interne, signature, organisation",
     "Employee ID, internal ID, signature, organisation", 0.7, 2),
    ("medical", "Données médicales", "Medical data", "Diagnostic, traitement (accès renforcé)",
     "Diagnosis, treatment (enhanced access)", 0.6, 3),
    ("confidential", "Informations confidentielles", "Confidential information", "Mentions « confidentiel », secret interne",
     "“Confidential” markings, internal secrets", 0.7, 1),
]


def seed(db: Session) -> None:
    for code, nf, ne, df, de, thr, sens in CATEGORIES:
        if not db.scalar(select(Category).where(Category.code == code)):
            db.add(Category(code=code, name_fr=nf, name_en=ne, desc_fr=df, desc_en=de, threshold=thr, sensitivity=sens))
    if not db.scalar(select(User).where(User.role == "admin")):
        import secrets as _s
        pw = settings.admin_password or _s.token_urlsafe(12) + "aA1"
        db.add(User(display_name="Administrateur", email=settings.admin_email.lower(), password_hash=hash_password(pw),
                    role="admin"))
        if not settings.admin_password:
            log.warning("=== Compte administrateur créé : %s / %s (à changer immédiatement) ===", settings.admin_email, pw)
            print(f"\n=== DocGuard — compte administrateur créé : {settings.admin_email} / {pw} ===\n", flush=True)
    db.commit()
