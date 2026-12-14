# Design

## Context

`backend/services/agents/_base.py` talks to Mistral's OpenAI-compatible endpoint (`https://api.mistral.ai/v1/chat/completions`) in two places: `_run_mistral_chat` (advisor multi-turn chat) and `_run_mistral_model` (structured JSON extraction for specialist/synthesis agents). Both read `choices[0].message.content` and pass it through `_mistral_content_text()`.

The default model (`config.py`: `mistral_model = "mistral-large-latest"`) is reasoning-capable. When it reasons, `content` becomes a list of blocks — `[{'type': 'thinking', 'thinking': [{'type': 'text', 'text': ...}]}, ...]`. In the reported incident the thinking consumed the entire `max_tokens` budget (log preview cut mid-sentence), so no final `{'type': 'text', ...}` block was emitted. `_mistral_content_text()` joins only `type == "text"` blocks, producing `""`, which surfaced to the user as an empty 200 response.

## Goals / Non-Goals

**Goals:**
- Advisor chat and structured extraction never return empty text when Mistral answers with thinking-only blocks.
- Reasoning is suppressed on these calls so the token budget goes to the answer, not the reasoning.
- Existing behavior for plain-string content and mixed thinking+text content is unchanged.

**Non-Goals:**
- Surfacing reasoning/thinking to the user as a separate channel (out of scope; fallback only).
- Changing the configured model or adding per-request model overrides.
- Frontend changes, API contract changes, config changes.

## Decisions

1. **Disable thinking in the request payload** — send `"thinking": {"type": "disabled"}` on both `_run_mistral_chat` and `_run_mistral_model`. Rationale: Mistral's chat completions API supports this parameter on reasoning models, and the advisor/extraction use cases want the final answer, not chain-of-thought. This is the primary fix: it stops the token budget from being eaten by thinking.
   - *Alternative considered*: raise `max_tokens`. Rejected as primary fix — reasoning length is unbounded and would make responses slow/expensive; kept as a non-change.
2. **Retry without the parameter on HTTP 400 or 422** — models without reasoning support reject the `thinking` field as an extra input: observed live as `422 {"type":"extra_forbidden","loc":["body","thinking"]}` (and 400 on some models). Mirror the existing Gemini `responseMimeType` retry pattern already in `_run_gemini_model`: on 400/422 with `thinking` in the error body, drop `thinking`, re-POST once. Rationale: keeps one code path working across all Mistral models without a model-name allowlist.
   - *Alternative considered*: only send `thinking: disabled` for known reasoning model names (magistral*). Rejected — brittle name matching; the 400-retry is self-adapting.
3. **Defensive fallback in `_mistral_content_text`** — if the content list has no `type == "text"` block, concatenate the text of `thinking` blocks (the `thinking` field is itself a list of `{'type': 'text', 'text': ...}` blocks). Rationale: even with thinking disabled, API-side truncation or a future model change should degrade to "partial answer" instead of a silent empty 200. This is a safety net, not the primary fix.
   - *Alternative considered*: raise an error on empty extraction. Rejected — the advisor endpoint already returns 200 with empty text today; erroring would be a worse UX than returning the partial reasoning.

## Risks / Trade-offs

- [Risk] The `thinking` parameter could be rejected with a status other than 400/422 on some models → Mitigation: retry only on 400/422 with `thinking` in the body; other statuses keep the existing `_mistral_error` handling.
- [Risk] Fallback text is reasoning, not a polished answer, and may be truncated mid-sentence → Mitigation: acceptable degradation vs. empty string; primary fix (thinking disabled) prevents it in the normal path.
- [Risk] Existing test `test_only_thinking_blocks` asserts thinking-only → `""`, enshrining the bug → Mitigation: update it to assert the fallback text (covered in tasks).

## Migration Plan

No migration needed — code-only change, deployed with the normal backend rebuild (`make rebuild`). Rollback is a git revert of `_base.py` and the test file.

## Follow-up: truncation persists on `mistral-large-latest` (field report)

After tasks 1–4 shipped, a live advisor chat still returned a truncated answer: `usage` showed `completion_tokens: 2000, reasoning_tokens: 1921`, i.e. thinking ran despite the payload. Root cause:

1. `"thinking": {"type": "disabled"}` is the **deprecated magistral native-reasoning** parameter. Current reasoning models (`mistral-large-latest` → mistral-large-4 family) disable thinking via **`reasoning_effort: "none"`** and reject `thinking` as an extra field. The 400/422 retry in `_mistral_post` then drops `thinking` and re-POSTs — with no thinking control at all, so the model reasons freely.
2. `max_tokens` is a **shared budget** between thinking and the answer. With `max_tokens=2000` (advisor chat, `ai_advisor_service.py:111`) and ~1921 tokens of thinking, only ~79 tokens remain for the answer → `finish_reason: "length"`, text truncated mid-sentence. The fallback in `_mistral_content_text` then returns the truncated thinking text (307 chars), which is what the user saw.

### Additional decisions

4. **Send `"reasoning_effort": "none"`** on both `_run_mistral_chat` and `_run_mistral_model` payloads (keep `"thinking": {"type": "disabled"}` for magistral compatibility). Generalize the `_mistral_post` retry: on HTTP 400/422, drop whichever of `thinking` / `reasoning_effort` the error body names (`loc` or message text), retry once.
   - *Live field report (2026-12-14)*: `mistral-large-latest` rejects `thinking` with 422 `extra_forbidden` **and** rejects `reasoning_effort: "none"` with 400 code 3051 (`supported values: [high, low, medium]`) — thinking cannot be fully disabled on this model. The old single-retry logic stopped after the 422, so the second POST carried the rejected `reasoning_effort: "none"` and the call died with a 500. Fix: `_mistral_post` now loops (max 2 retries, one per reasoning-control field) — drop `thinking` when named; downgrade `reasoning_effort` once to `"low"` when the body lists supported values, else drop it. If both are rejected the call proceeds with reasoning on, relying on the 8192 `max_tokens` budget (decision 5), the `finish_reason == "length"` warning (decision 6), and the thinking-text fallback.
   - *Alternative considered and rejected*: keep thinking enabled and poll/resume the truncated completion. Mistral's chat completions API has **no polling or continuation endpoint** — `finish_reason: "length"` means the completion is over; the only recovery is a new request with a larger `max_tokens` (optionally including the partial text as context). A "continue" follow-up call would re-run thinking and double latency/cost, so it is not adopted; the thinking-text fallback in `_mistral_content_text` already covers the degraded case.
5. **Raise the advisor chat budget**: `max_tokens` 2000 → 16384 (16K) in `ai_advisor_service.py`, so even if a model reasons despite the controls, the shared budget leaves room for a full answer. Live-probed API cap for `mistral-large-latest` (mistral-large-4): **262144 completion tokens** (262145 → 400 code 3058 `invalid_request_max_tokens`), documented in README.md; 16K chosen as a bounded worst case — `max_tokens` is only a cap, billing is on actual completion tokens, but an unbounded cap risks multi-minute runaway generations against the 120s httpx timeout.
6. **Detect truncation**: read `choices[0].finish_reason`; when `"length"`, log a warning including `usage` (and keep the thinking-text fallback). Optionally retry once with doubled `max_tokens` — decision: log-only for now, retry adds latency; revisit if reports continue.

## Open Questions

None — the fix is confined to one backend module, one caller constant, and its tests.
