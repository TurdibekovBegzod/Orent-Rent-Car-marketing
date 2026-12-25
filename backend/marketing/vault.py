"""Everything the marketing pages keep — the Meta app's keys, every brand (its name, Instagram, page, ad account and
Business IDs, competitors, token) and the checks' answers — is kept sealed: Fernet (AES-128-CBC + HMAC-SHA256) with
FIELD_ENCRYPTION_KEY, the one key .env holds for it. A copy of the database alone shows none of it.

Without FIELD_ENCRYPTION_KEY (only while developing: settings.py refuses to start without it in production) the key is
made from DJANGO_SECRET_KEY. Something sealed under another key does not open: it reads as missing, and is logged.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
from typing import Any, Optional

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings

logger = logging.getLogger(__name__)


def _fernet() -> Fernet:
    key = str(getattr(settings, "FIELD_ENCRYPTION_KEY", "") or "").strip()
    if key:
        return Fernet(key.encode())
    secret = str(settings.SECRET_KEY).encode()
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"rentcar.marketing.tokens\0" + secret).digest()))


def seal(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def unseal(sealed: str, name: str = "") -> Optional[str]:
    try:
        return _fernet().decrypt(str(sealed or "").encode()).decode()
    except (InvalidToken, ValueError):
        logger.warning("%s ochilmadi (FIELD_ENCRYPTION_KEY o'zgarganmi?): qayta kiritish kerak", name or "Shifrlangan qiymat")
        return None


def seal_json(value: Any) -> str:
    return seal(json.dumps(value, ensure_ascii=False, separators=(",", ":")))


def unseal_json(sealed: str, name: str = "") -> Any:
    """The value sealed, or None when it does not open."""
    text = unseal(sealed, name)
    if text is None:
        return None
    try:
        return json.loads(text)
    except ValueError:
        logger.warning("%s ochildi, lekin JSON emas", name or "Shifrlangan qiymat")
        return None
