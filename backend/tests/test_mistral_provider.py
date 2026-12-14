"""Tests for the Mistral AI provider integration in services/agents/_base.py."""
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from services.agents._base import _mistral_content_text, _mistral_error

class TestMistralContentText(unittest.TestCase):
    """_mistral_content_text must handle both string and list-of-blocks content."""

    def test_plain_string(self):
        self.assertEqual(_mistral_content_text("hello world"), "hello world")

    def test_list_with_thinking_and_text_blocks(self):
        content = [
            {"type": "thinking", "thinking": [{"type": "text", "text": "reasoning..."}]},
            {"type": "text", "text": "The answer is 42."},
            {"type": "text", "text": "Hope that helps."},
        ]
        self.assertEqual(_mistral_content_text(content), "The answer is 42. Hope that helps.")

    def test_list_text_only(self):
        content = [{"type": "text", "text": "just text"}]
        self.assertEqual(_mistral_content_text(content), "just text")

    def test_empty_list(self):
        self.assertEqual(_mistral_content_text([]), "")

    def test_none(self):
        self.assertEqual(_mistral_content_text(None), "")

    def test_only_thinking_blocks_falls_back_to_thinking_text(self):
        content = [{"type": "thinking", "thinking": [{"type": "text", "text": "hmm"}]}]
        self.assertEqual(_mistral_content_text(content), "hmm")

    def test_only_thinking_blocks_multiple_inner_texts(self):
        content = [{"type": "thinking", "thinking": [
            {"type": "text", "text": "part one"},
            {"type": "text", "text": "part two"},
        ]}]
        self.assertEqual(_mistral_content_text(content), "part one part two")

    def test_mixed_unknown_block_types_ignored(self):
        content = [
            {"type": "tool_call", "id": "abc"},
            {"type": "text", "text": "result"},
        ]
        self.assertEqual(_mistral_content_text(content), "result")


class TestMistralError(unittest.TestCase):

    def _resp(self, status_code: int, body: dict) -> MagicMock:
        r = MagicMock()
        r.status_code = status_code
        r.json.return_value = body
        return r

    def test_401_auth(self):
        r = self._resp(401, {"message": "Unauthorized"})
        self.assertIn("invalid or missing", _mistral_error(r))

    def test_429_rate_limit(self):
        r = self._resp(429, {"message": "Too many requests"})
        self.assertIn("rate limit", _mistral_error(r))

    def test_500_server(self):
        r = self._resp(500, {"message": "Internal error"})
        self.assertIn("temporarily unavailable", _mistral_error(r))

    def test_generic_message(self):
        r = self._resp(400, {"message": "bad request details"})
        self.assertIn("bad request details", _mistral_error(r))

    def test_non_json_body(self):
        r = MagicMock()
        r.status_code = 502
        r.json.side_effect = Exception("not json")
        self.assertIn("502", _mistral_error(r))


class TestMistralRunnersContentHandling(unittest.IsolatedAsyncioTestCase):
    """Verify _run_mistral_model and _run_mistral_chat handle list-content responses."""

    @patch("services.agents._base.httpx.AsyncClient")
    async def test_run_mistral_chat_extracts_text_from_blocks(self, mock_client_cls):
        from services.agents._base import _run_mistral_chat
        mock_resp = MagicMock()
        mock_resp.is_success = True
        mock_resp.json.return_value = {
            "choices": [{
                "message": {
                    "content": [
                        {"type": "thinking", "thinking": []},
                        {"type": "text", "text": "Portfolio looks healthy."},
                    ]
                }
            }]
        }
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mock_client_cls.return_value = mock_client

        result = await _run_mistral_chat(
            messages=[{"role": "user", "content": "hi"}],
            system="sys", model="mistral-large-latest", api_key="test-key-123456", max_tokens=100,
        )
        self.assertEqual(result, "Portfolio looks healthy.")

    @patch("services.agents._base.httpx.AsyncClient")
    async def test_run_mistral_model_extracts_json_from_blocks(self, mock_client_cls):
        from services.agents._base import _run_mistral_model
        mock_resp = MagicMock()
        mock_resp.is_success = True
        mock_resp.json.return_value = {
            "choices": [{
                "message": {
                    "content": [
                        {"type": "thinking", "thinking": []},
                        {"type": "text", "text": '{"score": 75, "trend": "BULLISH"}'},
                    ]
                }
            }]
        }
        mock_client = AsyncMock()
        mock_client.post.return_value = mock_resp
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mock_client_cls.return_value = mock_client

        result = await _run_mistral_model(
            system="sys", user_msg="analyze", model="ministral-8b-latest",
            api_key="test-key-123456", max_tokens=100,
        )
        self.assertEqual(result, {"score": 75, "trend": "BULLISH"})

    @staticmethod
    def _mock_client(mock_client_cls, responses):
        mock_client = AsyncMock()
        if isinstance(responses, list):
            mock_client.post.side_effect = responses
        else:
            mock_client.post.return_value = responses
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mock_client_cls.return_value = mock_client
        return mock_client

    @staticmethod
    def _resp(status_code, content, text=""):
        r = MagicMock()
        r.status_code = status_code
        r.is_success = 200 <= status_code < 300
        r.text = text
        r.json.return_value = {"choices": [{"message": {"content": content}}]}
        return r

    @patch("services.agents._base.httpx.AsyncClient")
    async def test_run_mistral_chat_thinking_only_returns_fallback_text(self, mock_client_cls):
        """Regression: thinking-only content (no text block) must not yield EMPTY."""
        from services.agents._base import _run_mistral_chat
        mock_client = self._mock_client(mock_client_cls, self._resp(200, [
            {"type": "thinking", "thinking": [{"type": "text", "text": "partial reasoning..."}]}
        ]))

        result = await _run_mistral_chat(
            messages=[{"role": "user", "content": "hi"}],
            system="sys", model="mistral-large-latest", api_key="test-key-123456", max_tokens=100,
        )
        self.assertEqual(result, "partial reasoning...")
        self.assertNotEqual(result, "")

    @patch("services.agents._base.httpx.AsyncClient")
    async def test_run_mistral_chat_sends_thinking_disabled_and_retries_on_400_and_422(self, mock_client_cls):
        """Models without reasoning support reject the extra 'thinking' field with
        HTTP 400 or 422 extra_forbidden — the call must be retried without it."""
        from services.agents._base import _run_mistral_chat
        bodies = {
            400: '{"message": "thinking is not supported for this model"}',
            422: '{"object":"error","message":{"detail":[{"type":"extra_forbidden","loc":["body","thinking"],"msg":"Extra inputs are not permitted","input":{"type":"disabled"}}]}}}',
        }
        for status, body in bodies.items():
            with self.subTest(status=status):
                resp_err = self._resp(status, None, text=body)
                resp_ok = self._resp(200, "the answer")
                mock_client = self._mock_client(mock_client_cls, [resp_err, resp_ok])

                result = await _run_mistral_chat(
                    messages=[{"role": "user", "content": "hi"}],
                    system="sys", model="mistral-large-latest", api_key="test-key-123456", max_tokens=100,
                )
                self.assertEqual(result, "the answer")
                self.assertEqual(mock_client.post.call_count, 2)
                first_payload = mock_client.post.call_args_list[0].kwargs["json"]
                second_payload = mock_client.post.call_args_list[1].kwargs["json"]
                self.assertEqual(first_payload.get("thinking"), {"type": "disabled"})
                self.assertNotIn("thinking", second_payload)

    @patch("services.agents._base.httpx.AsyncClient")
    async def test_run_mistral_chat_thinking_disabled_on_success(self, mock_client_cls):
        from services.agents._base import _run_mistral_chat
        mock_client = self._mock_client(mock_client_cls, self._resp(200, "ok"))

        await _run_mistral_chat(
            messages=[{"role": "user", "content": "hi"}],
            system="sys", model="mistral-large-latest", api_key="test-key-123456", max_tokens=100,
        )
        self.assertEqual(mock_client.post.call_count, 1)
        payload = mock_client.post.call_args.kwargs["json"]
        self.assertEqual(payload.get("thinking"), {"type": "disabled"})

    @patch("services.agents._base.httpx.AsyncClient")
    async def test_run_mistral_model_sends_thinking_disabled_and_parses_json(self, mock_client_cls):
        from services.agents._base import _run_mistral_model
        mock_client = self._mock_client(mock_client_cls, self._resp(200, [
            {"type": "thinking", "thinking": []},
            {"type": "text", "text": '{"score": 80}'},
        ]))

        result = await _run_mistral_model(
            system="sys", user_msg="analyze", model="ministral-8b-latest",
            api_key="test-key-123456", max_tokens=100,
        )
        self.assertEqual(result, {"score": 80})
        payload = mock_client.post.call_args.kwargs["json"]
        self.assertEqual(payload.get("thinking"), {"type": "disabled"})
        self.assertEqual(payload.get("reasoning_effort"), "none")
        self.assertEqual(payload.get("response_format"), {"type": "json_object"})

    @patch("services.agents._base.httpx.AsyncClient")
    async def test_run_mistral_chat_sends_reasoning_effort_none(self, mock_client_cls):
        """mistral-large-4 family only honors reasoning_effort: "none" to disable thinking."""
        from services.agents._base import _run_mistral_chat
        mock_client = self._mock_client(mock_client_cls, self._resp(200, "ok"))

        await _run_mistral_chat(
            messages=[{"role": "user", "content": "hi"}],
            system="sys", model="mistral-large-latest", api_key="test-key-123456", max_tokens=100,
        )
        self.assertEqual(mock_client.post.call_count, 1)
        payload = mock_client.post.call_args.kwargs["json"]
        self.assertEqual(payload.get("reasoning_effort"), "none")
        self.assertEqual(payload.get("thinking"), {"type": "disabled"})

    @patch("services.agents._base.httpx.AsyncClient")
    async def test_run_mistral_chat_retry_drops_only_rejected_field(self, mock_client_cls):
        """When the API rejects reasoning_effort (extra_forbidden), retry keeps thinking and vice versa."""
        from services.agents._base import _run_mistral_chat
        for rejected, body in {
            "reasoning_effort": '{"detail":[{"type":"extra_forbidden","loc":["body","reasoning_effort"]}]}',
            "thinking": '{"detail":[{"type":"extra_forbidden","loc":["body","thinking"]}]}',
        }.items():
            with self.subTest(rejected=rejected):
                resp_err = self._resp(422, None, text=body)
                resp_ok = self._resp(200, "the answer")
                mock_client = self._mock_client(mock_client_cls, [resp_err, resp_ok])

                result = await _run_mistral_chat(
                    messages=[{"role": "user", "content": "hi"}],
                    system="sys", model="some-model", api_key="test-key-123456", max_tokens=100,
                )
                self.assertEqual(result, "the answer")
                self.assertEqual(mock_client.post.call_count, 2)
                second_payload = mock_client.post.call_args_list[1].kwargs["json"]
                self.assertNotIn(rejected, second_payload)
                other = "thinking" if rejected == "reasoning_effort" else "reasoning_effort"
                self.assertIn(other, second_payload)

    @patch("services.agents._base.httpx.AsyncClient")
    async def test_run_mistral_chat_live_rejection_sequence_downgrades_to_low(self, mock_client_cls):
        """Live sequence on mistral-large-latest: 422 rejects 'thinking' (extra_forbidden),
        then 400 rejects reasoning_effort 'none' (supported: high/low/medium) — the third
        attempt must drop 'thinking' and downgrade reasoning_effort to 'low'."""
        from services.agents._base import _run_mistral_chat
        resp_422 = self._resp(422, None, text='{"detail":[{"type":"extra_forbidden","loc":["body","thinking"]}]}')
        resp_400 = self._resp(400, None, text='{"message":"reasoning_effort none is not supported for this model, supported values: [high, low, medium]","code":"3051"}')
        resp_ok = self._resp(200, "full answer")
        mock_client = self._mock_client(mock_client_cls, [resp_422, resp_400, resp_ok])

        result = await _run_mistral_chat(
            messages=[{"role": "user", "content": "hi"}],
            system="sys", model="mistral-large-latest", api_key="test-key-123456", max_tokens=100,
        )
        self.assertEqual(result, "full answer")
        self.assertEqual(mock_client.post.call_count, 3)
        final_payload = mock_client.post.call_args_list[2].kwargs["json"]
        self.assertNotIn("thinking", final_payload)
        self.assertEqual(final_payload.get("reasoning_effort"), "low")

    @patch("services.agents._base.httpx.AsyncClient")
    async def test_run_mistral_chat_finish_reason_length_does_not_raise(self, mock_client_cls):
        """finish_reason=length (truncated by shared max_tokens budget) is handled, not raised."""
        from services.agents._base import _run_mistral_chat
        resp = self._resp(200, [{"type": "text", "text": "partial answer..."}])
        resp.json.return_value["choices"][0]["finish_reason"] = "length"
        resp.json.return_value["usage"] = {"completion_tokens": 100, "reasoning_tokens": 90}
        mock_client = self._mock_client(mock_client_cls, resp)

        with self.assertLogs("services.agents._base", level="WARNING") as cm:
            result = await _run_mistral_chat(
                messages=[{"role": "user", "content": "hi"}],
                system="sys", model="mistral-large-latest", api_key="test-key-123456", max_tokens=100,
            )
        self.assertEqual(result, "partial answer...")
        self.assertTrue(any("TRUNCATED" in m for m in cm.output))


if __name__ == "__main__":
    unittest.main()
