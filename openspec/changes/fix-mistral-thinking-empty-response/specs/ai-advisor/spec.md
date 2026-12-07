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
