import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import SecretStr

from routers.advisor import (
    ChatRequest,
    chat as router_chat,
    delete_session,
    get_session_messages,
    list_sessions,
)
from services.ai_advisor_service import (
    AIAdvisorService,
    AdvisorProviderMismatchError,
    AdvisorResponse,
    AdvisorSessionNotFoundError,
)
from shared.models import AdvisorConversation, User

USER_ID = "00000000-0000-0000-0000-000000000001"
SESSION_ID = "00000000-0000-0000-0000-000000000002"
NEW_SESSION_ID = "00000000-0000-0000-0000-000000000003"


class _FakeResult:
    def __init__(self, items):
        self._items = list(items)

    def scalar_one_or_none(self):
        return self._items[0] if self._items else None

    def scalars(self):
        return self

    def all(self):
        return self._items


class _FakeDb:
    def __init__(self, responses=()):
        self._responses = list(responses)
        self.added = []
        self.deleted = []
        self.executed = []
        self.committed = False

    async def execute(self, query):
        self.executed.append(query)
        return _FakeResult(self._responses.pop(0) if self._responses else [])

    def add(self, obj):
        self.added.append(obj)

    async def flush(self):
        for obj in self.added:
            if getattr(obj, "id", None) is None:
                obj.id = NEW_SESSION_ID

    async def commit(self):
        self.committed = True

    async def delete(self, obj):
        self.deleted.append(obj)


def _user():
    return User(id=USER_ID, email="owner@example.com", cost_basis_method="FIFO")


def _conversation(provider="gemini", messages=None):
    now = datetime.now(timezone.utc)
    return AdvisorConversation(
        id=SESSION_ID,
        user_id=USER_ID,
        provider=provider,
        title="Earlier chat",
        messages=messages or [],
        total_input_tokens=0,
        total_output_tokens=0,
        last_active_at=now,
        created_at=now,
    )


def _service(db):
    service = AIAdvisorService(db, MagicMock(), MagicMock(), MagicMock())
    service._build_portfolio_block = AsyncMock(
        return_value="## Portfolio\n_No holdings found._"
    )
    return service


class AdvisorChatPersistenceTests(unittest.IsolatedAsyncioTestCase):
    async def test_new_chat_defaults_to_mistral_and_stores_timestamps(self):
        db = _FakeDb()
        service = _service(db)
        with patch("services.agents._base.call_chat_llm", new_callable=AsyncMock) as llm:
            llm.return_value = "Answer"
            response = await service.chat(user=_user(), message="Hello")

        self.assertEqual(response.provider, "mistral")
        self.assertEqual(response.session_id, NEW_SESSION_ID)
        self.assertEqual(llm.await_args.kwargs["provider"], "mistral")
        self.assertEqual(
            llm.await_args.kwargs["messages"],
            [{"role": "user", "content": "Hello"}],
        )
        conversation = db.added[0]
        self.assertEqual(conversation.provider, "mistral")
        self.assertEqual(conversation.title, "Hello")
        self.assertEqual([m["role"] for m in conversation.messages], ["user", "assistant"])
        for message in conversation.messages:
            self.assertIsNotNone(datetime.fromisoformat(message["created_at"]).tzinfo)
        self.assertTrue(db.committed)

    async def test_existing_chat_uses_stored_provider_and_appends(self):
        legacy = [
            {"role": "user", "content": "Earlier"},
            {"role": "assistant", "content": "Earlier answer"},
        ]
        conversation = _conversation(messages=legacy)
        db = _FakeDb([[conversation]])
        service = _service(db)
        with patch("services.agents._base.call_chat_llm", new_callable=AsyncMock) as llm:
            llm.return_value = "Next answer"
            response = await service.chat(
                user=_user(), message="Next", session_id=SESSION_ID
            )

        self.assertEqual(response.provider, "gemini")
        self.assertEqual(response.session_id, SESSION_ID)
        self.assertEqual(llm.await_args.kwargs["provider"], "gemini")
        self.assertEqual(
            llm.await_args.kwargs["messages"],
            [
                {"role": "user", "content": "Earlier"},
                {"role": "assistant", "content": "Earlier answer"},
                {"role": "user", "content": "Next"},
            ],
        )
        self.assertEqual(conversation.messages[:2], legacy)
        self.assertEqual(len(conversation.messages), 4)
        self.assertNotIn("created_at", conversation.messages[0])
        self.assertIn("created_at", conversation.messages[-2])
        self.assertIn("created_at", conversation.messages[-1])
        self.assertTrue(db.committed)

    async def test_unknown_session_is_rejected_without_llm_or_create(self):
        db = _FakeDb([[]])
        service = _service(db)
        with patch("services.agents._base.call_chat_llm", new_callable=AsyncMock) as llm:
            with self.assertRaises(AdvisorSessionNotFoundError):
                await service.chat(
                    user=_user(),
                    message="Hello",
                    session_id="00000000-0000-0000-0000-000000000099",
                )
        llm.assert_not_awaited()
        self.assertEqual(db.added, [])
        self.assertFalse(db.committed)

    async def test_malformed_session_is_rejected_before_query_or_llm(self):
        for session_id in ("", "not-a-uuid"):
            with self.subTest(session_id=session_id):
                db = _FakeDb()
                service = _service(db)
                with patch("services.agents._base.call_chat_llm", new_callable=AsyncMock) as llm:
                    with self.assertRaises(AdvisorSessionNotFoundError):
                        await service.chat(
                            user=_user(), message="Hello", session_id=session_id
                        )
                llm.assert_not_awaited()
                self.assertEqual(db.executed, [])
                self.assertEqual(db.added, [])
                self.assertFalse(db.committed)

    async def test_provider_mismatch_is_rejected_without_mutation(self):
        conversation = _conversation(
            messages=[{"role": "user", "content": "Earlier"}]
        )
        original = [dict(m) for m in conversation.messages]
        db = _FakeDb([[conversation]])
        service = _service(db)
        with patch("services.agents._base.call_chat_llm", new_callable=AsyncMock) as llm:
            with self.assertRaises(AdvisorProviderMismatchError) as raised:
                await service.chat(
                    user=_user(),
                    message="Hello",
                    session_id=SESSION_ID,
                    provider="openai",
                )
        self.assertEqual(raised.exception.stored_provider, "gemini")
        self.assertEqual(raised.exception.requested_provider, "openai")
        llm.assert_not_awaited()
        self.assertEqual(conversation.messages, original)
        self.assertFalse(db.committed)

    async def test_failed_llm_does_not_commit_partial_turn(self):
        db = _FakeDb()
        service = _service(db)
        with patch("services.agents._base.call_chat_llm", new_callable=AsyncMock) as llm:
            llm.side_effect = RuntimeError("provider failed")
            with self.assertRaisesRegex(RuntimeError, "provider failed"):
                await service.chat(user=_user(), message="Hello")
        self.assertEqual(db.added[0].messages, [])
        self.assertFalse(db.committed)


    async def test_failed_later_message_leaves_stored_messages_unchanged(self):
        stored = [
            {"role": "user", "content": "Earlier"},
            {"role": "assistant", "content": "Earlier answer"},
        ]
        conversation = _conversation(messages=[dict(m) for m in stored])
        db = _FakeDb([[conversation]])
        with patch("services.agents._base.call_chat_llm", new_callable=AsyncMock) as llm:
            llm.side_effect = httpx.ReadTimeout("slow")
            with self.assertRaises(httpx.ReadTimeout):
                await _service(db).chat(user=_user(), message="Next", session_id=SESSION_ID)
        self.assertEqual(conversation.messages, stored)
        self.assertFalse(db.committed)


class AdvisorProviderFailureTests(unittest.IsolatedAsyncioTestCase):
    """Router, service and provider code together; only the network is replaced."""

    KEY = "sk-secret-key-0123456789"

    async def _fail(self, provider, handler=None, key=KEY):
        """(status, detail) of a chat whose provider request is answered by handler."""
        from services.agents import _base

        real_client = httpx.AsyncClient
        keys = {
            f"{name}_api_key": SecretStr(key)
            for name in ("gemini", "openai", "mistral", "anthropic")
        }
        with (
            patch("routers.advisor._get_advisor", return_value=_service(_FakeDb())),
            patch.multiple(_base.settings, **keys),
            patch.object(
                _base.httpx, "AsyncClient",
                lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
            ),
            self.assertRaises(HTTPException) as raised,
        ):
            await router_chat(
                ChatRequest(message="Hello", provider=provider), current_user=_user(), db=MagicMock()
            )
        detail = raised.exception.detail
        self.assertNotIn(self.KEY, detail)
        self.assertNotIn("http", detail)
        return raised.exception.status_code, detail

    async def test_missing_key_and_unknown_provider_are_400(self):
        for provider, name in (
            ("gemini", "Gemini"), ("openai", "OpenAI"), ("mistral", "MISTRAL_API_KEY"), ("claude", "Anthropic"),
        ):
            with self.subTest(provider=provider):
                status, detail = await self._fail(provider, key="")
                self.assertEqual(status, 400)
                self.assertIn(name, detail)
        status, detail = await self._fail("nope")
        self.assertEqual(status, 400)
        self.assertIn("nope", detail)

    async def test_rate_limit_is_502_and_says_so(self):
        def handler(request):
            message = "This request would exceed your rate limit"
            return httpx.Response(429, json={"message": message, "error": {"message": message}})

        for provider in ("gemini", "openai", "mistral", "claude"):
            with self.subTest(provider=provider):
                status, detail = await self._fail(provider, handler)
                self.assertEqual(status, 502)
                self.assertIn("rate limit", detail)

    async def test_timeout_is_504_and_failed_connection_502(self):
        def timeout(request):
            raise httpx.ReadTimeout(f"{request.url}", request=request)

        def refused(request):
            raise httpx.ConnectError(f"{request.url}", request=request)

        for provider in ("gemini", "openai", "mistral", "claude"):
            with self.subTest(provider=provider):
                status, detail = await self._fail(provider, timeout)
                self.assertEqual(status, 504)
                self.assertIn("try again", detail)
                status, _ = await self._fail(provider, refused)
                self.assertEqual(status, 502)

    async def test_unexpected_answer_is_502(self):
        for response in (httpx.Response(200, text="<html>"), httpx.Response(200, json={"candidates": []})):
            with self.subTest(body=response.text):
                status, _ = await self._fail("gemini", lambda request: response)
                self.assertEqual(status, 502)

    async def test_streaming_route_is_gone(self):
        import main

        self.assertEqual(TestClient(main.app).get("/api/v1/advisor/chat/stream").status_code, 404)


class AdvisorChatRouterTests(unittest.IsolatedAsyncioTestCase):
    async def test_router_maps_unknown_session_to_404(self):
        advisor = SimpleNamespace(
            chat=AsyncMock(side_effect=AdvisorSessionNotFoundError("Session not found"))
        )
        with patch("routers.advisor._get_advisor", return_value=advisor):
            with self.assertRaises(HTTPException) as raised:
                await router_chat(
                    ChatRequest(message="Hello", session_id="missing"),
                    current_user=_user(),
                    db=MagicMock(),
                )
        self.assertEqual(raised.exception.status_code, 404)

    async def test_router_maps_provider_mismatch_to_409(self):
        advisor = SimpleNamespace(
            chat=AsyncMock(
                side_effect=AdvisorProviderMismatchError("gemini", "openai")
            )
        )
        with patch("routers.advisor._get_advisor", return_value=advisor):
            with self.assertRaises(HTTPException) as raised:
                await router_chat(
                    ChatRequest(
                        message="Hello", session_id=SESSION_ID, provider="openai"
                    ),
                    current_user=_user(),
                    db=MagicMock(),
                )
        self.assertEqual(raised.exception.status_code, 409)
        self.assertIn("Start a new chat", raised.exception.detail)

    async def test_router_preserves_omitted_provider_and_returns_active_provider(self):
        advisor = SimpleNamespace(
            chat=AsyncMock(
                return_value=AdvisorResponse(
                    content="Answer", session_id=SESSION_ID, provider="gemini"
                )
            )
        )
        with patch("routers.advisor._get_advisor", return_value=advisor):
            response = await router_chat(
                ChatRequest(message="Hello"),
                current_user=_user(),
                db=MagicMock(),
            )
        self.assertIsNone(advisor.chat.await_args.kwargs["provider"])
        self.assertEqual(response.provider, "gemini")


class AdvisorHistoryRouterTests(unittest.IsolatedAsyncioTestCase):
    def _last_sql(self, db):
        return str(db.executed[-1].compile(compile_kwargs={"literal_binds": True}))

    async def test_list_sessions_returns_provider_with_owner_filter_and_limit(self):
        conversation = _conversation(messages=[
            {"role": "user", "content": "Question"},
            {"role": "assistant", "content": "Answer"},
        ])
        db = _FakeDb([[conversation]])
        result = await list_sessions(current_user=_user(), db=db)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].provider, "gemini")
        self.assertEqual(result[0].message_count, 1)
        sql = self._last_sql(db)
        self.assertIn("advisor_conversations.user_id", sql)
        self.assertIn(USER_ID.replace("-", ""), sql)
        self.assertIn("LIMIT 50", sql)

    async def test_messages_include_metadata_and_legacy_text(self):
        created_at = "2026-12-18T10:15:00+00:00"
        conversation = _conversation(messages=[
            {"role": "user", "content": "Legacy question"},
            {"role": "assistant", "content": "New answer", "created_at": created_at},
            {"role": "assistant", "content": [
                {"type": "thinking", "thinking": []},
                {"type": "text", "text": "Legacy block answer"},
            ]},
            {"role": "tool", "content": "not user-facing"},
        ])
        db = _FakeDb([[conversation]])
        response = await get_session_messages(
            SESSION_ID, current_user=_user(), db=db
        )

        self.assertEqual(response.provider, "gemini")
        self.assertEqual(
            [m.content for m in response.messages],
            ["Legacy question", "New answer", "Legacy block answer"],
        )
        self.assertIsNone(response.messages[0].created_at)
        self.assertEqual(
            response.messages[1].created_at,
            datetime(2026, 12, 18, 10, 15, tzinfo=timezone.utc),
        )
        sql = self._last_sql(db)
        self.assertIn(SESSION_ID.replace("-", ""), sql)
        self.assertIn(USER_ID.replace("-", ""), sql)

    async def test_message_load_returns_404_for_missing_or_other_user_session(self):
        db = _FakeDb([[]])
        with self.assertRaises(HTTPException) as raised:
            await get_session_messages(
                SESSION_ID, current_user=_user(), db=db
            )
        self.assertEqual(raised.exception.status_code, 404)
        self.assertIn(USER_ID.replace("-", ""), self._last_sql(db))

    async def test_delete_session_is_owner_scoped_and_commits(self):
        conversation = _conversation()
        db = _FakeDb([[conversation]])
        await delete_session(SESSION_ID, current_user=_user(), db=db)

        self.assertEqual(db.deleted, [conversation])
        self.assertTrue(db.committed)
        sql = self._last_sql(db)
        self.assertIn(SESSION_ID.replace("-", ""), sql)
        self.assertIn(USER_ID.replace("-", ""), sql)

    async def test_delete_missing_session_returns_404_without_commit(self):
        db = _FakeDb([[]])
        with self.assertRaises(HTTPException) as raised:
            await delete_session(SESSION_ID, current_user=_user(), db=db)
        self.assertEqual(raised.exception.status_code, 404)
        self.assertEqual(db.deleted, [])
        self.assertFalse(db.committed)

    async def test_malformed_session_returns_404_before_query(self):
        for operation in (get_session_messages, delete_session):
            for session_id in ("", "not-a-uuid"):
                with self.subTest(operation=operation.__name__, session_id=session_id):
                    db = _FakeDb()
                    with self.assertRaises(HTTPException) as raised:
                        await operation(session_id, current_user=_user(), db=db)
                    self.assertEqual(raised.exception.status_code, 404)
                    self.assertEqual(db.executed, [])
                    self.assertEqual(db.deleted, [])
                    self.assertFalse(db.committed)


if __name__ == "__main__":
    unittest.main()
