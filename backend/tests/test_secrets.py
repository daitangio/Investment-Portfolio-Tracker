import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from pydantic import SecretStr

import main
from config import PLACEHOLDER_SECRETS, Settings
from shared.crypto import KEY_ID, LEGACY_KEY_ID, CredentialError, decrypt_secret, encrypt_secret

GOOD_A = "a1" * 32
GOOD_B = "b2" * 32


def _settings(jwt=GOOD_A, encryption=GOOD_B) -> Settings:
    return Settings(_env_file=None, jwt_secret_key=jwt, encryption_key=encryption)


class StartupSecretTests(unittest.TestCase):
    def test_strong_secrets_are_accepted(self):
        _settings().check_secrets()

    def test_unsafe_secrets_are_rejected_without_being_revealed(self):
        for value in ("", "   ", "short-secret", *PLACEHOLDER_SECRETS):
            for field, name in (("jwt", "JWT_SECRET_KEY"), ("encryption", "ENCRYPTION_KEY")):
                with self.subTest(name=name, value=value):
                    with self.assertRaises(RuntimeError) as ctx:
                        _settings(**{field: value}).check_secrets()
                    message = str(ctx.exception)
                    self.assertIn(name, message)
                    self.assertIn("openssl rand -hex 32", message)
                    if value.strip():
                        self.assertNotIn(value, message)

    def test_missing_settings_are_rejected(self):
        with patch.dict("os.environ", {}, clear=True), self.assertRaises(RuntimeError):
            Settings(_env_file=None).check_secrets()

    def test_application_does_not_start_with_a_placeholder(self):
        unsafe = _settings(jwt="your-jwt-secret-key-min-32-chars")
        with patch.object(main, "settings", unsafe), patch.object(main, "engine") as engine:
            with self.assertRaisesRegex(RuntimeError, "JWT_SECRET_KEY is a published placeholder"):
                with TestClient(main.app):
                    pass
        engine.begin.assert_not_called()


class CredentialEncryptionTests(unittest.TestCase):
    def _use_key(self, key):
        return patch("shared.crypto.get_settings", lambda: _settings(encryption=key))

    def test_round_trip(self):
        with self._use_key(GOOD_A):
            token = encrypt_secret("kraken-kéy")
            self.assertNotIn("kraken", token.decode())
            self.assertEqual(decrypt_secret(token, KEY_ID), "kraken-kéy")

    def test_missing_value_is_empty(self):
        self.assertEqual(decrypt_secret(None, KEY_ID), "")

    def test_wrong_key_and_altered_data_ask_to_reconnect(self):
        with self._use_key(GOOD_A):
            token = encrypt_secret("secret")
            with self.assertRaisesRegex(CredentialError, "Reconnect the account"):
                decrypt_secret(token[:-4] + b"AAAA", KEY_ID)
        with self._use_key(GOOD_B), self.assertRaisesRegex(CredentialError, "Reconnect the account"):
            decrypt_secret(token, KEY_ID)

    def test_plaintext_row_asks_for_the_migration(self):
        with self._use_key(GOOD_A), self.assertRaises(CredentialError) as ctx:
            decrypt_secret(b"plain-api-key", LEGACY_KEY_ID)
        self.assertIn("alembic upgrade head", str(ctx.exception))
        self.assertNotIn("plain-api-key", str(ctx.exception))

    def test_unsafe_key_cannot_encrypt(self):
        with self._use_key("dev-encryption-key-32bytes-here!"), self.assertRaises(RuntimeError):
            encrypt_secret("secret")


if __name__ == "__main__":
    unittest.main()
