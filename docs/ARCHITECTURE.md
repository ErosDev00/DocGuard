# Architecture DocGuard

```
Navigateur (HTML/JS pur, FR/EN)  ──HTTPS──►  FastAPI  ──►  SQLAlchemy ─► SQLite | PostgreSQL
                                               │
                                   ThreadPool (analyses asynchrones)
                                               │
   fichier chiffré (Fernet) ─► extraction ─► détection ─► fusion/scoring ─► résultats chiffrés
                              PyMuPDF/docx    règles regex + validateurs (IBAN mod97, Luhn, clé NIR)
                              Tesseract OCR   NER spaCy (optionnel) ou repli lexique de prénoms
```

| Dossier | Rôle |
|---|---|
| `backend/app/core` | config, chiffrement (Fernet), Argon2id + JWT, base de données |
| `backend/app/models` | utilisateurs, catégories, règles, documents, partages, analyses, extractions, détections, validations, exports, audit |
| `backend/app/ocr/engine.py` | extraction native/OCR, boîtes englobantes par mot |
| `backend/app/nlp` | `rules.py` (règles + validateurs), `ner.py`, `detector.py` (fusion) |
| `backend/app/services` | pipeline asynchrone, fichiers chiffrés/validation, droits d'accès, rétention, audit |
| `backend/app/export` | masquage (PDF/DOCX/TXT/image), rapports PDF/CSV |
| `backend/app/api` | routes REST (`/api/...`, doc interactive `/docs`) |
| `frontend/` | SPA sans dépendance ; `i18n.js` = traductions FR/EN |

**Choix de sécurité** : mots de passe Argon2id ; verrouillage après échecs ; jetons JWT révocables (`token_version`) ; contrôle d'accès systématique côté serveur ; fichiers et champs sensibles (texte, valeurs, contexte) chiffrés au repos ; masquage des valeurs selon rôle/catégorie ; audit sans contenu sensible ; CSP stricte, `nosniff`, `X-Frame-Options`, limitation de débit ; validation par signature de fichier ; protection ReDoS (`regex` avec timeout) ; anti-injection de formules CSV.

**Écarts assumés** : file de tâches = pool de threads (pas de Celery/Redis) ; aperçu = texte extrait surligné (pas de rendu image de la page) ; pas de LLM ; pas de SSO ; jeton stocké dans `localStorage` (alternative : cookie HttpOnly + CSRF si exigé par votre politique).
