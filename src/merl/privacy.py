"""Pseudonyms for names and phone numbers, made before a record is stored."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets

from merl.config import RUN


def key() -> bytes:
    if os.environ.get("MERL_PSEUDONYM_KEY"):
        return os.environ["MERL_PSEUDONYM_KEY"].encode()
    path = RUN / ".pseudonym_key"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(mode=0o600)
        path.write_text(secrets.token_hex(32))
    return path.read_text().strip().encode()


def pseudonym(value: str | None, secret: bytes) -> str | None:
    """Same person, same token. The token cannot be turned back without the key."""
    if value is None or not str(value).strip():
        return None
    normal = " ".join(str(value).lower().split())
    return "p_" + hmac.new(secret, normal.encode(), hashlib.sha256).hexdigest()[:20]
