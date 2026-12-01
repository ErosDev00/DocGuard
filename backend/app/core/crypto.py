"""Chiffrement au repos (Fernet) des fichiers et des champs sensibles en base."""
from cryptography.fernet import Fernet
from sqlalchemy import Text
from sqlalchemy.types import TypeDecorator

from .config import settings

_f = Fernet(settings.data_key.encode())


def encrypt_bytes(b: bytes) -> bytes:
    return _f.encrypt(b)


def decrypt_bytes(b: bytes) -> bytes:
    return _f.decrypt(b)


class EncryptedText(TypeDecorator):
    """Colonne texte chiffrée de manière transparente."""
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else _f.encrypt(value.encode()).decode()

    def process_result_value(self, value, dialect):
        return None if value is None else _f.decrypt(value.encode()).decode()
