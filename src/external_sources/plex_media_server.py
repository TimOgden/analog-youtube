
from dataclasses import dataclass
import hashlib
import json
import logging
import os
import pathlib
import time
from urllib.parse import urlencode

import requests
import urllib

from src.external_sources.cryptography import b64url, generate_ed25519_key_pair, generate_signed_jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
import xml.etree.ElementTree as ET


PLEX_PATH = 'https://clients.plex.tv/api/v2/'


def generate_jwk(public_key: Ed25519PublicKey) -> dict:
    # Extract raw 32-byte public key
    public_bytes = public_key.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )

    # Build public JWK
    jwk = {
        "kty": "OKP",
        "crv": "Ed25519",
        "x": b64url(public_bytes),
        "alg": "EdDSA",
    }

    # Generate RFC 7638 thumbprint for kid
    canonical = json.dumps(
        {
            "crv": jwk["crv"],
            "kty": jwk["kty"],
            "x": jwk["x"],
        },
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")

    jwk["kid"] = b64url(hashlib.sha256(canonical).digest())
    return jwk


def generate_pin(jwk: dict, client_identifier: str) -> dict:
    response = requests.post(
        urllib.parse.urljoin(PLEX_PATH, "pins"),
        headers={
            "X-Plex-Client-Identifier": client_identifier,
            "Accept": "application/json",
        },
        json={
            "jwk": jwk,
            "strong": True,
        },
        timeout=15,
    )

    response.raise_for_status()
    return response.json()


def get_plex_auth_url(pin_code: str, client_identifier: str, forward_url: str | None = None) -> str:
    params = {
        "clientID": client_identifier,
        "code": pin_code,
        "context[device][product]": 'Plex Web',
    }
    if forward_url is not None:
        params['forwardUrl'] = forward_url

    return f"https://app.plex.tv/auth#?{urlencode(params)}"


class AuthContext:
    POLLING_INTERVAL: int = 10
    MAX_ATTEMPTS: int = 10


class PlexMediaClient:
    def __init__(self, client_identifier: str):
        self.client_identifier = client_identifier

        self.jwk: dict | None = None
        self.pin: dict | None = None
        self.jwt_token: str | None = None
        self.private_key = None
        self.public_key = None
        self._token_path = self._get_token_path()

        if self._token_path.is_file():
            token = self._token_path.read_text(encoding="utf-8").strip()
            if token:
                self.jwt_token = token

        if self.jwt_token is None:
            auth_url = self.get_auth_url()
            logging.info("Authorize this Plex client by visiting: %s", auth_url)
            self.authenticate()

    def _get_token_path(self):
        token_directory = pathlib.Path(
            os.getenv("PLEX_TOKEN_DIR", "./data/plex-tokens")
        )
        token_directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        token_directory.chmod(0o700)

        identifier_hash = hashlib.sha256(
            self.client_identifier.encode("utf-8")
        ).hexdigest()
        return token_directory / f"{identifier_hash}.token"

    def _save_token(self, token: str) -> None:
        file_descriptor = os.open(
            self._token_path,
            os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
            0o600,
        )
        with os.fdopen(file_descriptor, "w", encoding="utf-8") as token_file:
            token_file.write(token)
            token_file.flush()
            os.fsync(token_file.fileno())
        self._token_path.chmod(0o600)

    @property
    def is_authenticated(self) -> bool:
        return self.jwt_token is not None

    def authenticate(self) -> None:
        for attempt in range(AuthContext.MAX_ATTEMPTS):
            if self.attempt_auth():
                return
            if attempt + 1 < AuthContext.MAX_ATTEMPTS:
                time.sleep(AuthContext.POLLING_INTERVAL)

        raise ConnectionRefusedError("Could not authenticate to Plex server")

    def get_auth_url(self) -> str:
        public_key, private_key = generate_ed25519_key_pair(
            self.client_identifier
        )
        self.private_key = private_key
        self.public_key = public_key
        self.jwk = generate_jwk(public_key)

        self.pin = generate_pin(self.jwk, self.client_identifier)
        logging.info(json.dumps({
            "id": self.pin["id"],
            "code": self.pin["code"],
            "clientIdentifier": self.pin["clientIdentifier"],
            "jwk": self.jwk,
        }, indent=2))
        auth_url = get_plex_auth_url(self.pin['code'], self.pin["clientIdentifier"])
        return auth_url

    def attempt_auth(self, refresh_nonce: str | None = None) -> bool:
        if self.jwk is None or self.pin is None or self.pin['id'] is None:
            return False

        signed_jwt = generate_signed_jwt(
            self.private_key,
            self.client_identifier,
            self.jwk["kid"],
            refresh_nonce=refresh_nonce
        )

        response = requests.get(
            urllib.parse.urljoin(PLEX_PATH, f'pins/{self.pin['id']}'),
            params={"deviceJWT": signed_jwt},
            headers={
                "X-Plex-Client-Identifier": self.client_identifier,
            },
            timeout=15
        )

        response.raise_for_status()

        tree = ET.ElementTree(ET.fromstring(response.text))
        root = tree.getroot()
        if root is None:
            raise ValueError('Could not parse pin from Plex')
        if root.attrib.get('authToken'):
            self.jwt_token = root.attrib['authToken']
            self._save_token(self.jwt_token)
            return True

        return False

    def _get_nonce(self) -> str:
        response = requests.get(
            urllib.parse.urljoin(PLEX_PATH, 'auth/nonce'),
            headers={
                'X-Plex-Client-Identifier': self.client_identifier
            }
        )

        response.raise_for_status()
        return json.loads(response.content)['nonce']

    def refresh_token(self) -> None:
        nonce = self._get_nonce()
        self.jwt = self.attempt_auth(refresh_nonce=nonce)
