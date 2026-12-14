# AI Advisor Specification

## Purpose

The AI advisor and multi-agent analysis pipeline support multiple LLM providers so users can choose the model that best fits their needs, budget, and privacy preferences. This capability covers provider selection, LLM dispatch, API key/model configuration, and the frontend provider UI across the advisor chat and asset analysis views.

## Requirements

### Requirement: Mistral as the default AI provider
The system SHALL accept `"mistral"` as a valid provider value in all provider dispatch paths — advisor chat (`call_chat_llm`), analysis synthesis (`call_synthesis_llm`), and specialist-agent cheap calls (`call_cheap_llm`) — and SHALL use `"mistral"` as the default when the request omits `provider` (backend request models, `ai_advisor_service.chat()`, and frontend provider selectors).

#### Scenario: Advisor chat with Mistral provider
- **WHEN** a user sends a chat message with `provider: "mistral"` (or omits it) and a valid `MISTRAL_API_KEY` is configured
- **THEN** the advisor responds using the Mistral model via `https://api.mistral.ai/v1/chat/completions`

#### Scenario: Analysis synthesis with Mistral provider
- **WHEN** a user runs asset analysis with `provider: "mistral"`
- **THEN** the synthesis agent calls Mistral's chat completions endpoint and returns a parsed analysis result with `_provider: "mistral"`

#### Scenario: Mistral in cheap-LLM fallback chain
- **WHEN** `call_cheap_llm` is invoked and neither local (Ollama/LM Studio) nor free-tier (Gemini) providers succeed, but a valid Mistral key is present
- **THEN** the specialist agent call falls back to Mistral's `ministral-8b-latest` (or configured cheap model)

### Requirement: Mistral API key configuration
The system SHALL read the Mistral API key from the `MISTRAL_API_KEY` environment variable and the synthesis model from `MISTRAL_MODEL` (default `mistral-large-latest`).

#### Scenario: Key not configured
- **WHEN** a Mistral provider call is attempted but `MISTRAL_API_KEY` is empty or a placeholder
- **THEN** the system raises a clear error: "Mistral API key not configured"

#### Scenario: Key configured via env
- **WHEN** `MISTRAL_API_KEY` is set in `.env` and the backend starts
- **THEN** `settings.mistral_api_key` holds the secret value and Mistral calls authenticate with `Authorization: Bearer <key>`

### Requirement: Mistral structured JSON output
The system SHALL request JSON-mode output from Mistral using `response_format: {"type": "json_object"}` for specialist agents, matching the existing OpenAI-compatible payload shape.

#### Scenario: Specialist agent gets valid JSON
- **WHEN** a specialist agent (technical/news/fundamental) calls Mistral with `response_format: {"type": "json_object"}`
- **THEN** the response `choices[0].message.content` contains parseable JSON matching the agent's pydantic output model

### Requirement: Frontend provider selector includes Mistral
The system SHALL display a "Mistral" button in the advisor chat provider selector and the analysis page provider selector, with a distinct color badge.

#### Scenario: Advisor page shows Mistral option
- **WHEN** the advisor page renders the provider selector
- **THEN** a "Mistral" button appears alongside Gemini, Claude, GPT-4o, Ollama, and LM Studio

#### Scenario: Analysis page shows Mistral option
- **WHEN** the analysis detail page renders the provider selector
- **THEN** a "Mistral" button appears in the cloud-provider group

#### Scenario: Analysis history labels Mistral
- **WHEN** an analysis result with `provider: "mistral"` appears in the history page
- **THEN** the provider column displays "Mistral"

### Requirement: Mistral error handling
The system SHALL surface meaningful error messages for common Mistral API failures (401 auth, 429 rate limit, 5xx server errors).

#### Scenario: Invalid API key
- **WHEN** Mistral returns HTTP 401
- **THEN** the error message indicates the API key is invalid or missing

#### Scenario: Rate limited
- **WHEN** Mistral returns HTTP 429
- **THEN** the error message indicates rate limiting and suggests retrying or upgrading the plan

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
The system SHALL send `"reasoning_effort": "none"` alongside `"thinking": {"type": "disabled"}` in Mistral chat and structured-extraction payloads, because mistral-large-4-family models (what `mistral-large-latest` resolves to) only honor `reasoning_effort: "none"` and reject the deprecated `thinking` field. On HTTP 400/422 the system SHALL retry dropping only the field named in the error body (up to 2 retries total).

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
