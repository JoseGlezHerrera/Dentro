"""Keys and links. There are no accounts: whoever holds the key of a place owns it."""

import base64
import hashlib
import hmac
import secrets
from uuid import UUID

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # Crockford's: nothing that looks like something else
LOOKALIKES = str.maketrans({"O": "0", "I": "1", "L": "1", "-": None, " ": None})
CODE_LETTERS = 12  # 60 bits: short enough to dictate, far too many to guess online
LINK_BYTES = 16  # 128 bits


def new_owner_key() -> str:
    return secrets.token_urlsafe(32)


def new_code() -> str:
    letters = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LETTERS))
    return "-".join(letters[i : i + 4] for i in range(0, CODE_LETTERS, 4))


class Keyring:
    """Only digests reach the database, so a leak of it opens no door."""

    def __init__(self, secret: str) -> None:
        self._secret = secret.encode()

    def _sign(self, purpose: str, value: bytes) -> bytes:
        return hmac.digest(self._secret, purpose.encode() + b"\0" + value, hashlib.sha256)

    def owner(self, key: str) -> bytes:
        return self._sign("owner", key.encode())

    def code(self, code: str) -> bytes:
        return self._sign("code", code.upper().translate(LOOKALIKES).encode())

    def link(self, token: str) -> bytes:
        return self._sign("link", token.encode())

    def link_token(self, link: UUID) -> str:
        """The owner can copy a link again later, although the database never holds it."""
        token = self._sign("link-token", link.bytes)[:LINK_BYTES]
        return base64.urlsafe_b64encode(token).rstrip(b"=").decode()


def same(given: str, expected: str) -> bool:
    return hmac.compare_digest(given.encode(), expected.encode())
