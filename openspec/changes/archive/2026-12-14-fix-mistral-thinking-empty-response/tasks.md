# Tasks

## 1. Backend fix in `backend/services/agents/_base.py`

- [x] 1.1 Add thinking-block fallback to `_mistral_content_text()`: when the content list contains no `type == "text"` block, concatenate the nested text of `thinking` blocks. Verify with `cd backend && ../.venv/bin/python -m pytest tests/test_mistral_provider.py -q` after updating the tests in task 2.1.
- [x] 1.2 Send `"thinking": {"type": "disabled"}` in the `_run_mistral_chat` payload; on HTTP 400 mentioning the `thinking` parameter, retry once without it (shared `_mistral_post` helper). Verify by mocking httpx in a new test asserting the payload contains the field and the retry happens (task 2.2).
- [x] 1.3 Send the same `"thinking": {"type": "disabled"}` (with 400 retry) in the `_run_mistral_model` JSON-extraction payload via the same `_mistral_post` helper. Verify with a mocked test that the JSON response is still parsed (task 2.3).

## 2. Regression tests in `backend/tests/test_mistral_provider.py`

- [x] 2.1 Update `test_only_thinking_blocks` to assert the thinking text is returned as fallback (not `""`), and add a test for a thinking-only response through `_run_mistral_chat` returning non-empty text. Verify: `cd backend && ../.venv/bin/python -m pytest tests/test_mistral_provider.py -q` passes — 19 passed.
- [x] 2.2 Add a test that `_run_mistral_chat` includes `"thinking": {"type": "disabled"}` in the request payload, and that a 400 response triggers exactly one retry without the field. Verify with the same pytest run — 19 passed.
- [x] 2.3 Add a test that `_run_mistral_model` sends `thinking: disabled` and still parses a JSON `text` block into a dict. Verify with the same pytest run — 19 passed.

## 3. Full verification

- [x] 3.1 Run the whole backend suite: `make test` (i.e. `cd backend && ../.venv/bin/python -m pytest tests -q`) and confirm no regressions. Verify by reading the pytest summary: 227 passed, 13 failed — all 13 in test_btpfacile.py (pre-existing fixture failures documented in LOG.md), plus the pre-existing test_borsa_history.py collection error; test_mistral_provider.py 19/19 passed.
- [x] 3.2 Validate the change artifacts: `openspec validate fix-mistral-thinking-empty-response --strict` exits clean ("Change ... is valid").

## 4. Handle 422 extra_forbidden for the thinking param (field report)

- [x] 4.1 In `_mistral_post`, retry without `thinking` on HTTP 422 as well as 400 when the response body mentions `thinking` (live API returns `422 extra_forbidden loc=["body","thinking"]`). Verify: `pytest tests/test_mistral_provider.py -q` — 19 passed.
- [x] 4.2 Extend the chat retry test to cover both 400 and 422 (subTest over both statuses, realistic 422 body). Verify with the same pytest run — 19 passed.
- [x] 4.3 Update spec delta + design to say 400/422, re-run full suite and `openspec validate fix-mistral-thinking-empty-response --strict`. Verify: suite shows only the pre-existing btpfacile/borsa_history failures; validate exits clean.

## 5. Fix residual truncation on reasoning models (mistral-large-4 family)

- [x] 5.1 Add `"reasoning_effort": "none"` to the `_run_mistral_chat` and `_run_mistral_model` payloads in `backend/services/agents/_base.py` (keep `"thinking": {"type": "disabled"}` for magistral models). Generalize `_mistral_post`: on HTTP 400/422, retry once dropping whichever of `thinking` / `reasoning_effort` appears in the error body. Verify: `cd backend && ../.venv/bin/python -m pytest tests/test_mistral_provider.py -q` — 22 passed.
- [x] 5.2 Raise advisor chat `max_tokens` from 2000 to 8192 in `backend/services/ai_advisor_service.py` (shared thinking+answer budget needs headroom).
- [x] 5.3 In `_run_mistral_chat` / `_run_mistral_model`, read `choices[0].finish_reason` and log a warning with `usage` when it is `"length"` (truncated by the shared token budget) — new `_mistral_warn_if_truncated` helper.
- [x] 5.4 Tests in `backend/tests/test_mistral_provider.py`: payload carries `reasoning_effort: "none"`; 400/422 retry drops only the rejected field; `finish_reason == "length"` is handled without raising. Verify: test_mistral_provider.py 22 passed; full suite 266 passed; `openspec validate fix-mistral-thinking-empty-response --strict` clean.

## 6. Handle live model rejections: multi-retry + downgrade to reasoning_effort low

- [x] 6.1 `_mistral_post` loops up to 2 retries on 400/422: drop `thinking` when named in the body; for `reasoning_effort`, downgrade once to `"low"` when the body lists supported values (live model: only high/low/medium, `"none"` → 400 code 3051), otherwise drop it. If both are rejected the request proceeds with reasoning on. Verify: `pytest tests/test_mistral_provider.py -q` — 23 passed (new test reproduces the exact 422→400→200 live sequence).
- [x] 6.2 Full suite + validate: 267 passed, `openspec validate fix-mistral-thinking-empty-response --strict` clean.
- [x] 6.3 Set advisor chat `max_tokens` 8192 → 16384 (16K) (`ai_advisor_service.py:111`). API cap probed live against `mistral-large-latest`: 262144 completion tokens max (262145 → 400 code 3058); 16K kept as bounded worst case. Verify: full suite still green, validate clean.
- [x] 6.4 Document the Mistral specifics in README.md: model `mistral-large-latest` (mistral-large-4), 262144 completion-token hard cap, advisor chat `max_tokens=16384`, reasoning-control fields.
