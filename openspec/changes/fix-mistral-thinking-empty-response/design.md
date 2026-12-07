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

## Open Questions

None — the fix is confined to one backend module and its tests.
