"""Stockage chiffré hors du répertoire public + validation stricte des fichiers importés."""
import hashlib
import io
import secrets
import zipfile
from pathlib import Path

from ..core.config import settings
from ..core.crypto import decrypt_bytes, encrypt_bytes

ALLOWED = {  # extension -> (kind, mime)
    ".pdf": ("pdf", "application/pdf"),
    ".docx": ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    ".txt": ("txt", "text/plain"),
    ".png": ("png", "image/png"),
    ".jpg": ("jpeg", "image/jpeg"),
    ".jpeg": ("jpeg", "image/jpeg"),
}


class FileError(Exception):
    def __init__(self, code: str):
        self.code = code


def sniff(data: bytes) -> str | None:
    """Type réel d'après la signature (et non l'extension déclarée)."""
    if data[:5] == b"%PDF-":
        return "pdf"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:4] == b"PK\x03\x04":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if "word/document.xml" in z.namelist() and "[Content_Types].xml" in z.namelist():
                    if sum(i.file_size for i in z.infolist()) > 300 * 1024 * 1024:
                        return None  # zip bomb
                    return "docx"
        except zipfile.BadZipFile:
            return None
        return None
    if b"\x00" not in data[:4096]:
        try:
            data[:200000].decode("utf-8")
            return "txt"
        except UnicodeDecodeError:
            try:
                data[:200000].decode("latin-1")
                return "txt"
            except UnicodeDecodeError:
                return None
    return None


def validate(filename: str, data: bytes, max_mb: int) -> tuple[str, str]:
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED:
        raise FileError("file_type_not_allowed")
    if len(data) == 0:
        raise FileError("file_empty")
    if len(data) > max_mb * 1024 * 1024:
        raise FileError("file_too_large")
    kind, mime = ALLOWED[ext]
    if sniff(data) != kind:
        raise FileError("file_content_mismatch")
    if kind == "pdf":
        import pymupdf
        try:
            d = pymupdf.open(stream=data, filetype="pdf")
            if d.needs_pass:
                raise FileError("file_encrypted")
            if d.page_count < 1:
                raise FileError("file_corrupt")
        except FileError:
            raise
        except Exception:
            raise FileError("file_corrupt")
    if kind == "docx":
        import docx
        try:
            docx.Document(io.BytesIO(data))
        except Exception:
            raise FileError("file_corrupt")
    if kind in ("png", "jpeg"):
        from PIL import Image
        try:
            im = Image.open(io.BytesIO(data))
            im.verify()
            if im.width * im.height > 60_000_000:
                raise FileError("file_too_large")
        except FileError:
            raise
        except Exception:
            raise FileError("file_corrupt")
    return kind, mime


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def save_encrypted(data: bytes) -> str:
    name = secrets.token_hex(24)  # nom interne aléatoire, sans extension
    (Path(settings.storage_dir) / name).write_bytes(encrypt_bytes(data))
    return name


def load_decrypted(name: str) -> bytes:
    return decrypt_bytes((Path(settings.storage_dir) / name).read_bytes())


def remove(name: str) -> None:
    p = Path(settings.storage_dir) / name
    try:
        if p.exists():
            size = p.stat().st_size
            p.write_bytes(secrets.token_bytes(size))  # écrasement simple avant suppression
            p.unlink()
    except OSError:
        pass
