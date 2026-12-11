from src.external_sources.plex_media_server import PlexMediaClient
from src.external_sources.cryptography import generate_ed25519_key_pair
import logging


def test_auth():
    PlexMediaClient('rewind_tv_abcd1234')


def test_ed25519_keys_are_reused_per_client_identifier(tmp_path, monkeypatch):
    monkeypatch.setenv("PLEX_KEY_DIR", str(tmp_path))

    first_public, first_private = generate_ed25519_key_pair("client-one")
    reused_public, reused_private = generate_ed25519_key_pair("client-one")
    second_public, _ = generate_ed25519_key_pair("client-two")

    assert first_private.private_bytes_raw() == reused_private.private_bytes_raw()
    assert first_public.public_bytes_raw() == reused_public.public_bytes_raw()
    assert first_public.public_bytes_raw() != second_public.public_bytes_raw()
    assert len(list(tmp_path.glob("*.pem"))) == 2


def test_client_loads_saved_token_without_starting_auth(tmp_path, monkeypatch):
    monkeypatch.setenv("PLEX_TOKEN_DIR", str(tmp_path))
    client_identifier = "client-one"
    token_path = tmp_path / (
        __import__("hashlib").sha256(client_identifier.encode()).hexdigest()
        + ".token"
    )
    token_path.write_text("saved-token", encoding="utf-8")

    def unexpected_auth(*args, **kwargs):
        raise AssertionError("Auth flow should not start when a token exists")

    monkeypatch.setattr(PlexMediaClient, "get_auth_url", unexpected_auth)
    monkeypatch.setattr(PlexMediaClient, "authenticate", unexpected_auth)

    client = PlexMediaClient(client_identifier)

    assert client.jwt_token == "saved-token"


def test_client_starts_auth_and_saves_token_when_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("PLEX_TOKEN_DIR", str(tmp_path))
    monkeypatch.setattr(PlexMediaClient, "get_auth_url", lambda self: "https://plex.test/auth")

    def authenticate(client):
        client.jwt_token = "new-token"
        client._save_token(client.jwt_token)

    monkeypatch.setattr(PlexMediaClient, "authenticate", authenticate)

    client = PlexMediaClient("client-one")

    assert client.jwt_token == "new-token"
    assert list(tmp_path.glob("*.token"))[0].read_text(encoding="utf-8") == "new-token"
