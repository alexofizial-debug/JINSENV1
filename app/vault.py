"""Cifrado en reposo de la base de datos (Fernet = AES-128-CBC + HMAC). La clave vive en el Administrador de
credenciales de Windows, no junto al archivo. Si `cryptography` o el almacén de claves no están disponibles,
JINSEN sigue funcionando con la base sin cifrar (y lo registra)."""
from __future__ import annotations

import logging

from .config import KEYRING_SERVICE

log = logging.getLogger(__name__)
MAGIC = b"JINSENENC1\n"


def get_db_key(create: bool = True) -> bytes | None:
    try:
        import keyring
        from cryptography.fernet import Fernet
        k = keyring.get_password(KEYRING_SERVICE, "db_key")
        if k:
            return k.encode()
        if not create:
            return None
        k = Fernet.generate_key().decode()
        keyring.set_password(KEYRING_SERVICE, "db_key", k)
        return k.encode()
    except Exception as e:  # noqa: BLE001
        log.warning("Cifrado de la base no disponible: %s", e)
        return None


def is_encrypted(blob: bytes) -> bool:
    return blob.startswith(MAGIC)


def encrypt(data: bytes, key: bytes) -> bytes:
    from cryptography.fernet import Fernet
    return MAGIC + Fernet(key).encrypt(data)


def decrypt(blob: bytes, key: bytes) -> bytes:
    from cryptography.fernet import Fernet
    return Fernet(key).decrypt(blob[len(MAGIC):])
