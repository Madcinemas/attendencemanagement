"""
auth.py
Password hashing and verification.

Per the synopsis's non-functional requirement ("passwords should be stored
as secure hashes, not plain text"), this uses PBKDF2-HMAC-SHA256 with a
random per-user salt via Python's built-in hashlib (no extra dependency).
"""

import hashlib
import hmac
import os

_ITERATIONS = 200_000


def hash_password(plain_password: str) -> str:
    """Return 'salt_hex$hash_hex' for storage in password_hash columns."""
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt, _ITERATIONS)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Check a plain-text password against a 'salt_hex$hash_hex' value."""
    try:
        salt_hex, digest_hex = stored_hash.split("$", 1)
    except (ValueError, AttributeError):
        return False
    salt = bytes.fromhex(salt_hex)
    expected = bytes.fromhex(digest_hex)
    actual = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt, _ITERATIONS)
    return hmac.compare_digest(expected, actual)
