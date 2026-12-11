import base64
from datetime import datetime, timedelta, timezone
import hashlib
import jwt
import os
import pathlib

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def generate_ed25519_key_pair(
    client_identifier: str,
) -> tuple[Ed25519PublicKey, Ed25519PrivateKey]:
    key_directory = pathlib.Path(
        os.getenv("PLEX_KEY_DIR", "./data/plex-keys")
    )
    key_directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    key_directory.chmod(0o700)

    identifier_hash = hashlib.sha256(client_identifier.encode("utf-8")).hexdigest()
    key_path = key_directory / f"{identifier_hash}.pem"

    try:
        private_key = _load_ed25519_private_key(key_path)
    except FileNotFoundError:
        private_key = Ed25519PrivateKey.generate()
        private_pem = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        try:
            file_descriptor = os.open(
                key_path,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
            )
        except FileExistsError:
            private_key = _load_ed25519_private_key(key_path)
        else:
            with os.fdopen(file_descriptor, "wb") as key_file:
                key_file.write(private_pem)
                key_file.flush()
                os.fsync(key_file.fileno())

    key_path.chmod(0o600)
    return private_key.public_key(), private_key


def _load_ed25519_private_key(key_path: pathlib.Path) -> Ed25519PrivateKey:
    private_key = serialization.load_pem_private_key(
        key_path.read_bytes(),
        password=None,
    )
    if not isinstance(private_key, Ed25519PrivateKey):
        raise ValueError(f"Stored key is not an Ed25519 private key: {key_path}")
    return private_key


def generate_signed_jwt(
    private_key,
    client_identifier: str,
    key_id: str,
    refresh_nonce: str | None = None
) -> str:
    now = datetime.now(timezone.utc)

    payload = {
        "aud": "plex.tv",
        "iss": client_identifier,
        "iat": now,
        "exp": now + timedelta(minutes=5)
    }
    if refresh_nonce:
        payload.update({
            'nonce': refresh_nonce,
            'scope': 'username,email,friendly_name'
        })

    headers = {
        "kid": key_id,
        "alg": "EdDSA"
    }
    if refresh_nonce:
        headers['typ'] = 'JWT'

    return jwt.encode(
        payload,
        private_key,
        algorithm="EdDSA",
        headers=headers
    )
