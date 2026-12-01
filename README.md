# DocGuard 🛡️

Plateforme web de **détection d'informations sensibles** dans des documents (PDF, DOCX, TXT, images), avec OCR, règles + NER, **revue humaine**, rapports et **copie masquée**. Interface **FR / EN** commutable à chaud.
Web platform to **detect sensitive information** in documents, with OCR, rules + NER, **human review**, reports and **redacted copies**. **FR / EN** switchable UI.

## Démarrage rapide / Quick start
```bash
./run.sh            # Windows: run.bat   → http://localhost:8000
# ou / or
cp .env.example .env && docker compose up -d --build
```
Le mot de passe admin initial est affiché dans la console s'il n'est pas défini (`admin@docguard.local`).
The initial admin password is printed in the console if not configured.

📖 **[Guide d'utilisation (FR)](docs/GUIDE_UTILISATEUR.md)** · **[User guide (EN)](docs/USER_GUIDE.en.md)** · [Architecture](docs/ARCHITECTURE.md) · API : `/docs`

## Contenu
`backend/` API FastAPI, OCR, détection, export, tests (`pytest`) · `frontend/` interface · `docker/` + `docker-compose.yml` · `docs/` guides
