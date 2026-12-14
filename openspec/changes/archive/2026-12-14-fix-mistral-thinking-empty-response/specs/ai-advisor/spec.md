# Spec Delta

## ADDED Requirements

### Requirement: Mistral chat never returns an empty answer for thinking-only responses
The system SHALL extract assistant text from Mistral chat completion content blocks such that a response containing only `thinking` blocks (no `text` block) still yields the thinking text as a non-empty fallback, instead of an empty string.

#### Scenario: Response with both thinking and text blocks
- **WHEN** Mistral returns `message.content` as a list containing `thinking` blocks followed by `text` blocks
- **THEN** the advisor receives only the concatenated `text` block contents, exactly as before

#### Scenario: Response with thinking blocks only (reasoning consumed the token budget)
- **WHEN** Mistral returns `message.content` as a list containing only `{'type': 'thinking', 'thinking': [{'type': 'text', 'text': ...}]}` blocks and no `text` block
- **THEN** the advisor receives the concatenated thinking text (non-empty) as a fallback rather than an empty string

#### Scenario: Plain string content unchanged
- **WHEN** Mistral returns `message.content` as a plain string (older/non-reasoning models)
- **THEN** the string is returned unchanged

### Requirement: Reasoning is disabled for Mistral advisor and extraction calls
The system SHALL send `"thinking": {"type": "disabled"}` in the request payload of Mistral chat and structured-extraction calls so reasoning-capable models (e.g. `mistral-large-latest`) return a plain `text` content block instead of spending the `max_tokens` budget on thinking.

#### Scenario: Reasoning-capable model accepts thinking disabled
- **WHEN** a Mistral call is made with `"thinking": {"type": "disabled"}` and the model supports the parameter
- **THEN** the API responds 200 with `message.content` containing a `text` block holding the full answer

#### Scenario: Non-reasoning model rejects the thinking parameter
- **WHEN** a Mistral call sends `"thinking": {"type": "disabled"}` and the API responds HTTP 400 or 422 (`extra_forbidden` on `body.thinking`) because the model does not support the parameter
- **THEN** the system automatically retries the same request once without the `thinking` field and uses that response

#### Scenario: Structured JSON extraction also disables thinking
- **WHEN** a specialist/synthesis agent calls Mistral with `response_format: {"type": "json_object"}`
- **THEN** the request also carries `"thinking": {"type": "disabled"}` (with the same 400 retry), so JSON-mode responses are not truncated by reasoning

### Requirement: Reasoning is disabled via `reasoning_effort` on current Mistral reasoning models
The system SHALL send `"reasoning_effort": "none"` alongside `"thinking": {"type": "disabled"}` in Mistral chat and structured-extraction payloads, because mistral-large-4-family models (what `mistral-large-latest` resolves to) only honor `reasoning_effort: "none"` and reject the deprecated `thinking` field. On HTTP 400/422 the system SHALL retry once dropping only the field named in the error body.

#### Scenario: mistral-large-latest accepts reasoning_effort none
- **WHEN** a Mistral call sends `"reasoning_effort": "none"` to a mistral-large-4-family model
- **THEN** the response contains no `thinking` block and `usage.reasoning_tokens` is 0, leaving the full `max_tokens` budget for the answer

#### Scenario: Retry drops only the rejected field
- **WHEN** the API responds 400/422 naming `reasoning_effort` (or `thinking`) in the error body
- **THEN** the retry payload omits only that field and keeps the other, using the retry response

#### Scenario: Model supports reasoning but not "none" (live mistral-large-latest)
- **WHEN** the API responds 400 with code 3051 (`reasoning_effort none is not supported`, supported values high/low/medium) after an earlier 422 rejected `thinking`
- **THEN** the system retries again (up to 2 retries total): `thinking` stays dropped and `reasoning_effort` is downgraded once to `"low"`; if rejected again it is dropped, and the call proceeds with reasoning enabled relying on the raised `max_tokens`, the truncation warning, and the thinking-text fallback — it SHALL NOT surface a 500 to the user

### Requirement: Advisor chat token budget leaves room for the answer
The advisor chat SHALL use `max_tokens` of 16384 (16K), because `max_tokens` is a shared budget between reasoning and the final answer; 2000 tokens allowed reasoning to consume ~96% of the budget and truncate the answer (`finish_reason: "length"`).

#### Scenario: API cap documented, bounded value chosen
- **WHEN** the Mistral model is `mistral-large-latest` (mistral-large-4)
- **THEN** the hard API cap of 262144 completion tokens is documented in README.md (verified live: 262145 → HTTP 400 code 3058), and 16384 is used as a bounded worst case rather than the absolute max

#### Scenario: Truncation is detected and logged
- **WHEN** a Mistral chat response has `choices[0].finish_reason == "length"`
- **THEN** the backend logs a warning including `usage` (reasoning vs completion tokens) instead of silently returning truncated text
