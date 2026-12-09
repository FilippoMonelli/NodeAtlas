"""
Encryption of secrets saved in the database (currently: the LDAP service account password).

Fernet (AES-128-CBC + HMAC-SHA256) with a key derived from Django's secret key, or from
DJANGO_FIELD_KEY if set. It protects the password in database backups and in a dump read by
mistake; it does not protect against someone with access to the application server (the key is there too): that is
the limit of any password the app must be able to use on its own.

If the key changes (new or lost SECRET_KEY) values already encrypted can no longer be read: decrypt()
returns None and the administrator must enter the password again.
"""

import base64
import os

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.conf import settings

PREFIX = "v1:"


def _fernet() -> Fernet:
    material = os.environ.get("DJANGO_FIELD_KEY") or settings.SECRET_KEY
    # The info string comes from the application's first name: never change it, it derives the key of the saved secrets.
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"lavagna-backup/secrets/v1").derive(material.encode())
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(text: str) -> str:
    return PREFIX + _fernet().encrypt(text.encode()).decode() if text else ""


def decrypt(token: str):
    """The plain text; '' if there is nothing; None if it cannot be decrypted."""
    if not token:
        return ""
    if not token.startswith(PREFIX):
        return None
    try:
        return _fernet().decrypt(token[len(PREFIX):].encode()).decode()
    except (InvalidToken, ValueError):
        return None
