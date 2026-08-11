"""Argon2 password hashing; hashes are never written to audit events."""
from pwdlib import PasswordHash

_password_hash = PasswordHash.recommended()

def hash_password(password: str) -> str:
    if len(password) < 12: raise ValueError("Password must be at least 12 characters.")
    return _password_hash.hash(password)

def verify_password(password: str, password_hash: str) -> bool:
    return _password_hash.verify(password, password_hash)
