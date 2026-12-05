"""Cryptographic utilities for Virtual Keys and Provider secret encryption."""

import base64
import hashlib
import secrets

from cryptography.fernet import Fernet

from app.core.config import get_settings


def hash_api_key(raw_key: str) -> str:
    """Return SHA-256 hex digest for a virtual API key."""
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def generate_virtual_key(prefix: str = "ag_live") -> tuple[str, str, str]:
    """Generate a new virtual key and return (raw_key, display_prefix, sha256_hash)."""
    token = secrets.token_hex(16)
    raw_key = f"{prefix}_{token}"
    display_prefix = raw_key[:14]
    return raw_key, display_prefix, hash_api_key(raw_key)


def _get_fernet() -> Fernet:
    """Build a Fernet instance from configured master key or deterministic dev secret."""
    settings = get_settings()
    if settings.master_encryption_key:
        key_bytes = settings.master_encryption_key.encode("utf-8")
        return Fernet(key_bytes)

    digest = hashlib.sha256(settings.admin_api_key.encode("utf-8")).digest()
    derived_key = base64.urlsafe_b64encode(digest)
    return Fernet(derived_key)


def encrypt_secret(plaintext: str) -> str:
    """Encrypt an upstream provider API key for storage."""
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt a stored upstream provider API key."""
    return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
