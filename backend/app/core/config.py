"""Configuration de DocGuard (variables d'environnement, préfixe DOCGUARD_)."""
import json
import secrets
from pathlib import Path

from cryptography.fernet import Fernet
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DOCGUARD_", env_file=".env", extra="ignore")

    app_name: str = "DocGuard"
    engine_version: str = "1.0.0"
    database_url: str = f"sqlite:///{ROOT / 'storage' / 'docguard.db'}"
    storage_dir: str = str(ROOT / "storage" / "files")
    frontend_dir: str = str(ROOT / "frontend")
    secret_key: str = ""          # signature JWT
    data_key: str = ""            # clé Fernet (chiffrement au repos)
    token_minutes: int = 60
    allow_registration: bool = False
    admin_email: str = "admin@docguard.local"
    admin_password: str = ""      # si vide : généré et affiché une fois dans les logs
    lockout_attempts: int = 5
    lockout_minutes: int = 15
    analysis_workers: int = 2
    max_pages: int = 200
    # valeurs par défaut des paramètres modifiables par l'administrateur
    max_upload_mb: int = 20
    retention_days: int = 30
    ocr_langs: str = "fra+eng"
    ocr_min_quality: int = 60


settings = Settings()


def _load_or_create_keys() -> None:
    """En développement, génère et persiste les clés si elles ne sont pas fournies."""
    if settings.secret_key and settings.data_key:
        return
    path = Path(settings.storage_dir).parent / ".secrets.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(path.read_text()) if path.exists() else {}
    if "secret_key" not in data:
        data["secret_key"] = secrets.token_urlsafe(48)
    if "data_key" not in data:
        data["data_key"] = Fernet.generate_key().decode()
    path.write_text(json.dumps(data))
    try:
        path.chmod(0o600)
    except OSError:
        pass
    settings.secret_key = settings.secret_key or data["secret_key"]
    settings.data_key = settings.data_key or data["data_key"]


_load_or_create_keys()
Path(settings.storage_dir).mkdir(parents=True, exist_ok=True)
