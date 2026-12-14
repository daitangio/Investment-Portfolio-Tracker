# Proposal

## Why

Mistral advisor chat intermittently returns an empty answer with HTTP 200. The configured default model `mistral-large-latest` is reasoning-capable: Mistral then returns `message.content` as a list of blocks, and when the reasoning ("thinking") consumes the whole `max_tokens` budget the response contains only a `{'type': 'thinking', ...}` block and no `{'type': 'text', ...}` block. The backend's `_mistral_content_text()` helper joins only `type == "text"` blocks, so it extracts `""`, the advisor logs `chat OUTPUT: ... len=0 preview=EMPTY`, and the user gets a 200 with no content. The log shows the thinking text truncated mid-sentence ("$27,267.6"), confirming the token budget was exhausted before a final text block was produced.

## What Changes

- Disable reasoning on Mistral chat/structured calls by sending `"thinking": {"type": "disabled"}` in the request payload, with a retry without the parameter when the API rejects it (HTTP 400) for non-reasoning models — mirroring the existing Gemini `responseMimeType` retry pattern.
- Make `_mistral_content_text()` defensive: when the content list has no `type == "text"` block, fall back to extracting the text from `thinking` blocks (whose `thinking` field is a nested list of text blocks), so a truncated thinking-only response still yields usable text instead of an empty string.
- Update the existing test that enshrines thinking-only → `""` and add regression tests for thinking-only content and for the thinking-disabled payload + 400 retry.
- No API contract changes; no frontend changes; no config changes.

## Follow-up (field report): answer still truncated on mistral-large-latest

Live logs after the fix showed `completion_tokens: 2000, reasoning_tokens: 1921` — thinking still ran. Root cause: `thinking: {type: disabled}` is the deprecated magistral parameter; current `mistral-large-latest` (mistral-large-4 family) requires `reasoning_effort: "none"` and rejects `thinking`, so the 400/422 retry dropped all thinking control. Additionally `max_tokens` is a shared thinking+answer budget, so 2000 left only ~79 tokens for the answer. The follow-up plan (design + tasks section 5) adds `reasoning_effort: "none"`, a targeted retry, `max_tokens` 2000 → 8192 for advisor chat, and `finish_reason == "length"` detection.

## Capabilities

### New Capabilities

(none — this fixes existing behavior)

### Modified Capabilities

- `ai-advisor`: Mistral provider responses SHALL never yield an empty assistant message when the API returns thinking-only content blocks; reasoning SHALL be disabled for advisor chat and structured extraction calls so the model's answer arrives as a text block.

## Impact

- Backend only: `backend/services/agents/_base.py` (`_mistral_content_text` fallback; `_run_mistral_chat` and `_run_mistral_model` payloads with `thinking: disabled` + 400 retry) and `backend/tests/test_mistral_provider.py` (update `test_only_thinking_blocks`, add regression tests).
- Both Mistral call paths benefit: advisor chat (`call_chat_llm`) and specialist/synthesis JSON extraction (`call_cheap_llm` / `call_synthesis_llm`), since both extract content via `_mistral_content_text`.
- No database, API, or frontend impact.
