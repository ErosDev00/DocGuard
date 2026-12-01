# DocGuard — User Guide (English)

> Version française : [GUIDE_UTILISATEUR.md](GUIDE_UTILISATEUR.md)

DocGuard detects sensitive information (identity, contact details, official IDs, financial, professional and medical data, confidentiality markings) in **PDF, DOCX, TXT, PNG and JPEG** files, lets you **review every detection**, then produces **reports** and a **redacted copy**. The interface is available in **French and English** — use the **FR | EN** switch at the top right (your choice is remembered).

## 1. Installation
**Docker (recommended: PostgreSQL + Tesseract + spaCy)**
1. `cp .env.example .env` and set `DOCGUARD_SECRET_KEY`, `DOCGUARD_DATA_KEY` (commands are in the file), `POSTGRES_PASSWORD`, admin email/password.
2. `docker compose up -d --build` (use `WITH_SPACY=0` for a lighter image) → open **http://localhost:8000**.
3. ⚠️ **Back up `DOCGUARD_DATA_KEY` separately**: it encrypts files and results; without it data is unrecoverable.

**Local (demo/dev)**: Python 3.10+, Tesseract (`tesseract-ocr`, `tesseract-ocr-fra`, `tesseract-ocr-eng`). Run `./run.sh` (Windows: `run.bat`) → http://localhost:8000. If no admin password is configured, it is **printed once in the console** (account `admin@docguard.local`). Without Tesseract, images and scanned PDFs are flagged "OCR unavailable". Optional statistical NER: `pip install spacy && python -m spacy download fr_core_news_sm en_core_web_sm`; otherwise a rules + first-name-lexicon fallback is used (`/api/health` shows the active engine).

**Production**: always put DocGuard behind an HTTPS reverse proxy; back up the database, the `storage` volume and the key.

## 2. Roles
| Action | Reader | Analyst | Admin |
|---|:-:|:-:|:-:|
| View shared documents/results | ✅ (values masked) | ✅ | ✅ (all) |
| Import / analyse / delete own documents | ❌ | ✅ | ✅ |
| Confirm, reject, recategorise, add | ❌ | ✅ (own docs) | ✅ |
| PDF/CSV reports | ✅ | ✅ | ✅ |
| Redacted copy, sharing | ❌ | ✅ | ✅ |
| Users, categories, rules, settings, audit | ❌ | ❌ | ✅ |

Users only see their own and shared documents (admins see all) — enforced server-side. **Enhanced-access categories** (official IDs, financial, medical) show clear values only to the document owner and admins (🔒 otherwise).

## 3. Workflow
1. **Sign in.** 5 failed attempts lock the account for 15 minutes. Sessions last 60 minutes; logging out revokes all your tokens. Change your password under **My account** (10+ chars, upper, lower, digit).
2. **Import** (Documents page, drag & drop, up to 20 files). Checks: allowed extension, **real type verified from content**, size limit (20 MB default), non-empty, not corrupt, PDF not password-protected. Files are **encrypted at rest**.
3. **Analyse.** Runs in the background with per-page progress. Text is extracted natively or by **OCR** (images, scanned pages), then rules + entity recognition run, overlaps are merged and a confidence score is assigned. *Partially successful* means some pages had poor/unavailable OCR — re-read the document.
4. **Review.** Statuses: **To review** (above category threshold), **To verify (low confidence)**, **Confirmed**, **Rejected**. Use category chips, status filter, value search and the highlighted text viewer (yellow to review, orange to verify, green confirmed, grey rejected). Row buttons: ✓ confirm · ✗ reject (false positive) · ↺ reopen · category selector · ⏱ history. **Manual addition**: type the exact text seen on the displayed page, pick a category; all occurrences on that page are added as confirmed.
5. **Export.** PDF report, CSV report (`;`-separated, UTF-8 BOM) — both contain only **partially masked values**. **Redacted copy**: only **confirmed** detections are masked, the original is never modified, you are warned if unreviewed detections remain, and generation is refused if none is confirmed.

| Format | Redaction method |
|---|---|
| PDF | black boxes + **real removal of the underlying text** (and pixels for scanned pages); metadata cleared |
| Image | black rectangles; EXIF not copied |
| TXT | `[REDACTED]` / `[MASQUÉ]` depending on UI language |
| DOCX | **all occurrences** of confirmed values replaced by `█████` (body, tables, headers/footers); formatting of a paragraph may be simplified if a value spans several styles |

6. **Share** (read-only, tick users) and **Delete** (permanent: document, analyses, exports; files overwritten first).

## 4. Administration
Users (create, role, enable/disable — also clears a lockout, reset password; any change revokes that user's sessions) · Categories (enable, **confidence threshold**) · Custom rules (regex + category, e.g. `DOS-\d{6}`; invalid or expensive patterns are rejected) · Settings (upload size, **retention days** — 0 = unlimited, hourly automatic purge + "Purge now", OCR languages `fra+eng`, OCR quality threshold) · Audit log (technical identifiers only, never sensitive content).

## 5. Limits — please read
- **An automatic detection is not proof.** False positives/negatives exist; always review before disclosure.
- Person names are hardest: context rules ("Name:", "Dr") are reliable; without spaCy, out-of-context names are only found when they start with a common first name from the built-in lexicon.
- OCR quality depends on the scan (≥ 200 dpi, straight, contrasted). No handwriting. Rotated PDF pages and mixed text/image pages are not guaranteed.
- Scores are not calibrated. The bundled evaluation (`backend/scripts/evaluate.py`) is **tiny and synthetic** — measure on your own documents.
- Analyses run in a server thread pool (`DOCGUARD_ANALYSIS_WORKERS`); beyond one instance you need an external queue (Celery/Redis not included).

## 6. Troubleshooting
"OCR unavailable" → install Tesseract + language packs · `ner: heuristic` → spaCy not installed (normal) · locked account → wait 15 min or admin disable/enable · unreadable data after migration → `DOCGUARD_DATA_KEY` differs from the original · "content ≠ extension" → file isn't the type it claims · download 404 → export expired by retention, regenerate.

## 7. Developers
`cd backend && pip install -r requirements-dev.txt && pytest` · interactive API at **/docs** · see [ARCHITECTURE.md](ARCHITECTURE.md).
