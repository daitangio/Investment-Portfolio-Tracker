import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx

import main  # noqa: F401 — sets the logging configuration under test
from config import Settings
from routers.sync import ConnectBrokerRequest, ConnectExchangeRequest, connect_broker, connect_exchange
from services.sync_service import SyncService
from shared.crypto import KEY_ID, LEGACY_KEY_ID, decrypt_secret, encrypt_secret
from shared.models import ApiCredential

USER = SimpleNamespace(id="u1")
KEY = "a1" * 32
FLEX_XML = "<FlexQueryResponse></FlexQueryResponse>"
SEND_XML = "<R><Status>Success</Status><ReferenceCode>REF</ReferenceCode></R>"


def _use_key(key):
    return patch("shared.crypto.get_settings", lambda: Settings(_env_file=None, encryption_key=key))


def _db(*results):
    """Session whose successive queries return the given single results."""
    found = []
    for item in results:
        result = MagicMock()
        result.scalar_one_or_none.return_value = item
        found.append(result)
    return SimpleNamespace(execute=AsyncMock(side_effect=found), add=MagicMock(), commit=AsyncMock())


class CredentialTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        for patcher in (_use_key(KEY), patch("services.sync_service.cache_invalidate_user", AsyncMock())):
            patcher.start()
            self.addCleanup(patcher.stop)

    def _assert_encrypted(self, cred, **expected):
        self.assertEqual(cred.encryption_key_id, KEY_ID)
        for column, plain in expected.items():
            stored = getattr(cred, column)
            self.assertNotIn(plain.encode(), stored)
            self.assertEqual(decrypt_secret(stored, KEY_ID), plain)

    async def test_connect_exchange_encrypts_new_and_updated_credentials(self):
        body = ConnectExchangeRequest(account_id="a1", provider="kraken", api_key="KEY-1", api_secret="SECRET-1")
        db = _db(object(), None)
        await connect_exchange(body, USER, db)
        self._assert_encrypted(db.add.call_args[0][0], encrypted_api_key="KEY-1", encrypted_api_secret="SECRET-1")

        legacy = ApiCredential(encrypted_api_key=b"OLD", encrypted_api_secret=b"OLD", encryption_key_id=LEGACY_KEY_ID)
        await connect_exchange(body, USER, _db(object(), legacy))
        self._assert_encrypted(legacy, encrypted_api_key="KEY-1", encrypted_api_secret="SECRET-1")

    async def test_connect_broker_encrypts_new_and_updated_credentials(self):
        body = ConnectBrokerRequest(account_id="a1", provider="IBKR", access_token="TOKEN-1", query_id="QUERY-1")
        db = _db(object(), None)
        await connect_broker(body, USER, db)
        self._assert_encrypted(db.add.call_args[0][0], encrypted_access_token="TOKEN-1", encrypted_api_key="QUERY-1")

        legacy = ApiCredential(encrypted_access_token=b"OLD", encrypted_api_key=b"OLD", encryption_key_id=LEGACY_KEY_ID)
        await connect_broker(body, USER, _db(object(), legacy))
        self._assert_encrypted(legacy, encrypted_access_token="TOKEN-1", encrypted_api_key="QUERY-1")

    async def _sync(self, credential, handler):
        account = SimpleNamespace(id="a1", sync_status=None, last_synced_at=None)
        db = _db(account, credential)
        service = SyncService(db)
        await service.http.aclose()
        service.http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with patch("services.sync_service.asyncio.sleep", AsyncMock()):
            result = await service.sync_account("a1", "u1")
        await service.close()
        db.add.assert_not_called()
        return result, account

    def _ibkr(self, key_id=KEY_ID):
        return ApiCredential(
            provider="IBKR",
            encrypted_access_token=encrypt_secret("TOKEN-1"),
            encrypted_api_key=encrypt_secret("QUERY-1"),
            encryption_key_id=key_id,
        )

    async def test_provider_receives_the_original_credentials(self):
        requests = []

        def handler(request):
            requests.append(request)
            return httpx.Response(200, text=SEND_XML if "SendRequest" in request.url.path else FLEX_XML)

        result, account = await self._sync(self._ibkr(), handler)
        self.assertNotIn("error", result)
        self.assertEqual(account.sync_status, "SYNCED")
        self.assertEqual((requests[0].url.params["t"], requests[0].url.params["q"]), ("TOKEN-1", "QUERY-1"))

    async def test_unusable_credentials_never_reach_the_provider(self):
        def handler(request):
            self.fail("The provider was contacted")

        with _use_key("b2" * 32):
            changed_key = self._ibkr()
        for credential, message in (
            (changed_key, "Reconnect the account"),
            (self._ibkr(LEGACY_KEY_ID), "Run the database migration"),
        ):
            with self.subTest(message=message):
                result, account = await self._sync(credential, handler)
                self.assertIn(message, result["error"])
                self.assertEqual(account.sync_status, "ERROR")

    async def test_provider_errors_do_not_reveal_the_token(self):
        with self.assertLogs(level="INFO") as logs:
            result, _ = await self._sync(self._ibkr(), lambda request: httpx.Response(503))
        self.assertEqual(result["error"], "IBKR Flex request failed (HTTP 503)")
        self.assertNotIn("TOKEN-1", "".join(logs.output))


if __name__ == "__main__":
    unittest.main()
