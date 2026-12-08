"""Шифрование пользовательских ключей, чтобы они не лежали в репозитории открыто.

Ключ шифрования лежит в секрете BOT_ENCRYPTION_KEY; в state/state.json
хранится только зашифрованная строка.
"""

from cryptography.fernet import Fernet

EMPTY = ""


def encrypt(value: str, key: str) -> str:
    if not value:
        return ""
    if not key:
        return ""
    return Fernet(key.encode()).encrypt(value.encode()).decode()


def decrypt(value: str, key: str) -> str:
    if not value:
        return ""
    if not key:
        return ""
    try:
        return Fernet(key.encode()).decrypt(value.encode()).decode()
    except Exception:
        return ""


def generate() -> str:
    return Fernet.generate_key().decode()
