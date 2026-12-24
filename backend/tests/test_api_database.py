"""Login and data ownership through HTTP requests against a real Postgres.

Runs when TEST_DATABASE_URL is set and is skipped otherwise. The database is emptied
first, so its name must end in _test. Only Redis and external providers are faked.
"""
import asyncio
import os
import sys
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text, update
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

import database
from config import get_settings
from main import app
from shared.auth import create_access_token
from shared.models import AnalysisResult, User
from shared.schema import ensure_schema

URL = os.environ.get("TEST_DATABASE_URL", "")
PASSWORD = "correct horse battery"
_patches = ExitStack()
_sessions = None


def _checked_url(url: str) -> str:
    name = make_url(url).database or ""
    if not name.endswith("_test"):
        raise RuntimeError(f"TEST_DATABASE_URL names '{name}': these tests erase it, so it must end in _test")
    return url


async def _reset(engine) -> None:
    async with engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))
    await ensure_schema(engine)


def setUpModule():
    global _sessions
    if not URL:
        if os.environ.get("CI"):
            raise RuntimeError("TEST_DATABASE_URL is required in CI")
        raise unittest.SkipTest("TEST_DATABASE_URL is not set")
    engine = create_async_engine(_checked_url(URL), poolclass=NullPool)
    _sessions = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    redis = SimpleNamespace(
        get=AsyncMock(return_value=None), setex=AsyncMock(), delete=AsyncMock(), keys=AsyncMock(return_value=[]),
    )
    offline = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(404)))
    for patcher in (
        patch.object(get_settings(), "database_url", URL),
        patch.object(get_settings(), "jwt_secret_key", SecretStr("test-only-" * 5)),
        patch.object(database, "AsyncSessionLocal", _sessions),
        patch("shared.cache.get_redis", AsyncMock(return_value=redis)),
        patch("shared.http._client", offline),
        patch("services.agents._base.call_chat_llm", AsyncMock(return_value="Answer")),
    ):
        _patches.enter_context(patcher)
    try:
        asyncio.run(_reset(engine))
    except BaseException:
        _patches.close()
        raise


def tearDownModule():
    _patches.close()


async def _run(statement=None, add=None):
    async with _sessions() as db:
        if add is not None:
            db.add(add)
        else:
            await db.execute(statement)
        await db.commit()
    return add


class _ApiTests(unittest.TestCase):
    _users = 0

    def setUp(self):
        # Not used as a context manager, so startup is skipped
        self.api = TestClient(app)

    def register(self):
        _ApiTests._users += 1
        email = f"user{_ApiTests._users}@example.com"
        resp = self.api.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD})
        self.assertEqual(resp.status_code, 201, resp.text)
        return SimpleNamespace(id=resp.json()["user_id"], email=email, token=resp.json()["access_token"])

    def call(self, user, method, path, expect=200, **kwargs):
        token = getattr(user, "token", user)
        resp = self.api.request(method, f"/api/v1{path}", headers={"Authorization": f"Bearer {token}"}, **kwargs)
        self.assertEqual(resp.status_code, expect, f"{method} {path}: {resp.text}")
        return resp.json() if resp.content else None


class LoginTests(_ApiTests):
    def login(self, email, password=PASSWORD):
        return self.api.post("/api/v1/auth/login", json={"email": email, "password": password})

    def test_register_and_login_give_a_working_token(self):
        user = self.register()
        self.assertEqual(self.call(user, "GET", "/auth/me")["email"], user.email)
        login = self.login(user.email)
        self.assertEqual(login.status_code, 200)
        self.assertEqual(self.call(login.json()["access_token"], "GET", "/auth/me")["id"], user.id)
        again = self.api.post("/api/v1/auth/register", json={"email": user.email, "password": PASSWORD})
        self.assertEqual(again.status_code, 409)

    def test_wrong_password_and_unknown_user_are_rejected(self):
        user = self.register()
        self.assertEqual(self.login(user.email, "wrong").status_code, 401)
        self.assertEqual(self.login("nobody@example.com").status_code, 401)

    def test_expired_token_is_rejected(self):
        user = self.register()
        with patch.object(get_settings(), "jwt_expiry_minutes", -1):
            expired = create_access_token(user.id, user.email)
        self.call(expired, "GET", "/auth/me", expect=401)

    def test_altered_tokens_are_rejected(self):
        user, other = self.register(), self.register()
        header, _, signature = user.token.split(".")
        # Another user's identity under this user's signature
        self.call(f"{header}.{other.token.split('.')[1]}.{signature}", "GET", "/auth/me", expect=401)
        with patch.object(get_settings(), "jwt_secret_key", SecretStr("another-key-" * 4)):
            forged = create_access_token(user.id, user.email)
        self.call(forged, "GET", "/auth/me", expect=401)

    def test_deactivated_user_is_rejected(self):
        user = self.register()
        asyncio.run(_run(update(User).where(User.id == user.id).values(is_active=False)))
        self.call(user, "GET", "/auth/me", expect=401)
        self.assertEqual(self.login(user.email).status_code, 401)


class OwnershipTests(_ApiTests):
    """User A owns one record of each kind; user B must not see, change or delete any."""

    def setUp(self):
        super().setUp()
        self.a, self.b = self.register(), self.register()
        self.account = self.call(
            self.a, "POST", "/portfolio/accounts", expect=201,
            json={"name": "A", "account_type": "BROKERAGE", "currency": "EUR"},
        )["id"]
        self.deposit = self.call(self.a, "POST", "/transactions/", expect=201, json=self._deposit())["id"]
        self.session = self.call(self.a, "POST", "/advisor/chat", json={"message": "Private question"})["session_id"]
        self.analysis = asyncio.run(_run(add=AnalysisResult(
            user_id=self.a.id, symbol="ABC", name="ABC", asset_class="EQUITY",
            provider="mistral", horizon="MEDIUM", rec="BUY",
        ))).id
        self.before = self._everything_of_a()

    def tearDown(self):
        self.assertEqual(self._everything_of_a(), self.before, "User A's data changed")

    def _deposit(self):
        return {
            "account_id": self.account, "transaction_type": "DEPOSIT", "net_amount": 1000,
            "currency": "EUR", "transacted_at": "2026-01-02T00:00:00Z",
        }

    def _everything_of_a(self):
        return [self.call(self.a, "GET", path) for path in (
            "/portfolio/accounts/all", "/transactions/", "/advisor/sessions",
            f"/advisor/sessions/{self.session}/messages", "/analysis/history",
        )]

    def test_owner_sees_the_records(self):
        accounts, transactions, sessions, messages, analyses = self.before
        self.assertEqual([a["id"] for a in accounts], [self.account])
        self.assertEqual([t["id"] for t in transactions], [self.deposit])
        self.assertEqual([s["id"] for s in sessions], [self.session])
        self.assertEqual(messages["messages"][0]["content"], "Private question")
        self.assertEqual([i["id"] for i in analyses["items"]], [self.analysis])
        self.assertEqual(self.call(self.a, "GET", "/portfolio/summary")["cash_balance"], 1000)

    def test_accounts(self):
        account = f"/portfolio/accounts/{self.account}"
        self.assertEqual(self.call(self.b, "GET", "/portfolio/accounts"), [])
        self.assertEqual(self.call(self.b, "GET", "/portfolio/accounts/all"), [])
        self.assertEqual(self.call(self.b, "GET", f"{account}/holdings"), [])
        summary = self.call(self.b, "GET", "/portfolio/summary", params={"account_ids": self.account})
        self.assertEqual((summary["cash_balance"], summary["holdings"]), (0, []))
        self.call(self.b, "PATCH", account, expect=404, json={"is_active": False})
        self.call(self.b, "DELETE", account, expect=404)

    def test_transactions(self):
        self.assertEqual(self.call(self.b, "GET", "/transactions/"), [])
        self.assertEqual(self.call(self.b, "GET", "/transactions/", params={"account_id": self.account}), [])
        self.call(self.b, "POST", "/transactions/", expect=404, json=self._deposit())
        self.call(
            self.b, "POST", "/transactions/import", expect=404,
            data={"account_id": self.account}, files={"file": ("t.csv", b"date,type\n")},
        )
        self.call(self.b, "DELETE", f"/transactions/{self.deposit}", expect=404)

    def test_advisor_conversations(self):
        self.assertEqual(self.call(self.b, "GET", "/advisor/sessions"), [])
        self.call(self.b, "GET", f"/advisor/sessions/{self.session}/messages", expect=404)
        self.call(self.b, "POST", "/advisor/chat", expect=404, json={"message": "Hi", "session_id": self.session})
        self.call(self.b, "DELETE", f"/advisor/sessions/{self.session}", expect=404)

    def test_saved_analyses(self):
        self.assertEqual(self.call(self.b, "GET", "/analysis/history")["items"], [])
        self.assertEqual(self.call(self.b, "GET", "/analysis/stats")["total_analyses"], 0)
        outcome = {"outcome_price": 1, "outcome_correct": True}
        self.call(self.b, "PATCH", f"/analysis/{self.analysis}/outcome", expect=404, json=outcome)
        self.call(self.b, "DELETE", f"/analysis/{self.analysis}", expect=404)

    def test_owner_can_change_and_delete(self):
        """The 404s above come from ownership, not from requests that fail for everyone."""
        outcome = {"outcome_price": 1, "outcome_correct": True}
        self.call(self.a, "PATCH", f"/analysis/{self.analysis}/outcome", json=outcome)
        self.call(self.a, "DELETE", f"/analysis/{self.analysis}", expect=204)
        self.call(self.a, "POST", "/advisor/chat", json={"message": "Again", "session_id": self.session})
        self.call(self.a, "DELETE", f"/advisor/sessions/{self.session}", expect=204)
        self.call(self.a, "DELETE", f"/transactions/{self.deposit}", expect=204)
        self.call(self.a, "PATCH", f"/portfolio/accounts/{self.account}", json={"is_active": False})
        self.call(self.a, "DELETE", f"/portfolio/accounts/{self.account}", expect=204)
        self.before = [[], [], [], None, []]
        self._everything_of_a = lambda: self.before


class DatabaseNameTests(unittest.TestCase):
    def test_other_names_are_refused(self):
        self.assertTrue(_checked_url("postgresql+asyncpg://u:p@localhost/investiq_test"))
        for name in ("investment_platform", "test_data", ""):
            with self.subTest(name=name), self.assertRaises(RuntimeError):
                _checked_url(f"postgresql+asyncpg://u:p@localhost/{name}")


if __name__ == "__main__":
    unittest.main()
