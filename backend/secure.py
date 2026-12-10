"""Encryption + hashing helpers for player data (CPF, admin authenticator secrets, session tokens).

- CPF: stored encrypted (Fernet / AES-128-CBC + HMAC) and as a keyed HMAC-SHA256 fingerprint for the
  one-account-per-CPF unique index. The plaintext CPF never stays in the database.
- Session tokens: only their SHA-256 hash is stored, so a database leak does not expose live sessions.
"""
import hashlib
import hmac
import os

from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")
_KEY = os.environ.get("CPF_ENC_KEY", "").strip()
if not _KEY:
    raise RuntimeError("CPF_ENC_KEY ausente: a chave de criptografia dos dados dos jogadores é obrigatória")
_F = Fernet(_KEY.encode())
_HMAC_KEY = hashlib.sha256(b"cpf-fingerprint:" + _KEY.encode()).digest()


def encrypt(text: str) -> str:
    return _F.encrypt(text.encode()).decode()


def decrypt(token: str) -> str | None:
    try:
        return _F.decrypt(token.encode()).decode()
    except (InvalidToken, ValueError):
        return None


def cpf_fields(cpf: str) -> dict:
    """Fields stored for a CPF: fingerprint (unique), ciphertext and the masked form shown to the player."""
    return {"cpf_hash": hmac.new(_HMAC_KEY, cpf.encode(), hashlib.sha256).hexdigest(),
            "cpf_enc": encrypt(cpf), "cpf_mask": f"***.***.{cpf[6:9]}-{cpf[9:]}"}


def token_hash(token: str) -> str:
    return "h:" + hashlib.sha256(token.encode()).hexdigest()
