# Spec Delta

## MODIFIED Requirements

### Requirement: Mistral as the default AI provider
The system SHALL accept `"mistral"` as a valid provider value in all provider dispatch paths — advisor chat (`call_chat_llm`), analysis synthesis (`call_synthesis_llm`), and specialist-agent cheap calls (`call_cheap_llm`) — and SHALL use `"mistral"` as the default when a new advisor conversation omits `provider` (backend request models, `ai_advisor_service.chat()`, and frontend provider selectors). For an existing advisor conversation, the system SHALL use its stored provider instead of applying the new-conversation default.

#### Scenario: Advisor chat with Mistral provider
- **WHEN** a user sends a chat message with `provider: "mistral"` (or omits it while creating a new conversation) and a valid `MISTRAL_API_KEY` is configured
- **THEN** the advisor responds using the Mistral model via `https://api.mistral.ai/v1/chat/completions`

#### Scenario: Analysis synthesis with Mistral provider
- **WHEN** a user runs asset analysis with `provider: "mistral"`
- **THEN** the synthesis agent calls Mistral's chat completions endpoint and returns a parsed analysis result with `_provider: "mistral"`

#### Scenario: Mistral in cheap-LLM fallback chain
- **WHEN** `call_cheap_llm` is invoked and neither local (Ollama/LM Studio) nor free-tier (Gemini) providers succeed, but a valid Mistral key is present
- **THEN** the specialist agent call falls back to Mistral's `ministral-8b-latest` (or configured cheap model)

#### Scenario: Existing conversation retains its provider
- **WHEN** a user sends a message to an existing conversation whose stored provider is not Mistral and omits `provider`
- **THEN** the advisor uses the conversation's stored provider rather than defaulting to Mistral

## ADDED Requirements

### Requirement: Advisor turns are persisted server-side
The system SHALL save each successfully completed advisor user/assistant turn in a server-side conversation owned by the authenticated user and SHALL retain it across browser reloads and new browser sessions.

#### Scenario: First completed turn creates a saved conversation
- **WHEN** a user sends the first advisor message and receives a response
- **THEN** the system returns a session identifier and stores both messages for that user and session

#### Scenario: Saved turn survives a reload
- **WHEN** the user reloads the advisor and opens a previously saved conversation
- **THEN** the stored messages are returned and displayed without relying on browser-local chat storage

### Requirement: Advisor history is owner-scoped
The system SHALL restrict conversation listing, loading, continuation, and deletion to the authenticated owner and SHALL NOT reveal or modify another user's conversation.

#### Scenario: Another user's session is requested
- **WHEN** a user attempts to load, continue, or delete a session owned by someone else
- **THEN** the system returns a not-found response and leaves the session unchanged

#### Scenario: History contains only the current user's sessions
- **WHEN** the authenticated user requests the conversation list
- **THEN** only conversations owned by that user are returned

### Requirement: Saved conversations can be browsed and loaded
The system SHALL provide a history list containing each saved conversation's title, last-active time, and message count, and SHALL load the messages for the selected conversation.

#### Scenario: User selects a saved conversation
- **WHEN** the user selects a conversation from the history list
- **THEN** its stored messages are displayed and it becomes the active conversation

### Requirement: The latest conversation is restored automatically
When the advisor page opens, the system SHALL automatically select and load the most recently active conversation, or display an empty new-chat state when no saved conversation exists.

#### Scenario: Saved history exists
- **WHEN** the advisor page opens and at least one conversation belongs to the user
- **THEN** the most recently active conversation and its messages are loaded automatically

#### Scenario: No saved history exists
- **WHEN** the advisor page opens and the user has no conversations
- **THEN** the page displays the empty composer without creating a conversation

### Requirement: A saved conversation can be continued
The system SHALL append each new completed turn to the selected conversation when its session identifier is supplied, rather than creating a replacement conversation.

#### Scenario: User continues a restored conversation
- **WHEN** the user sends a message while a saved conversation is active
- **THEN** the new user and assistant messages are appended to that same session and its last-active time is updated

#### Scenario: Session identifier is no longer valid
- **WHEN** the user submits a message with an unknown or inaccessible session identifier
- **THEN** the system rejects the request instead of silently creating a replacement conversation

### Requirement: A saved conversation can be deleted
The system SHALL allow the authenticated owner to delete a saved conversation and SHALL remove it from subsequent history listings and message loads.

#### Scenario: Owner deletes the active conversation
- **WHEN** the owner confirms deletion of the active conversation
- **THEN** the conversation is deleted and the advisor returns to an empty new-chat state or selects another conversation

### Requirement: The provider is fixed for each conversation
The system SHALL store the selected provider when a conversation is created and SHALL use that provider for every later message in the conversation; changing provider SHALL require starting a new conversation.

#### Scenario: Existing conversation keeps its provider
- **WHEN** a user sends another message to a conversation created with a particular provider
- **THEN** the stored provider is used even if the request omits the provider field

#### Scenario: Provider change is attempted within a conversation
- **WHEN** a request supplies a provider different from the active conversation's stored provider
- **THEN** the request is rejected and the conversation's provider and messages remain unchanged

#### Scenario: User starts a new conversation with another provider
- **WHEN** the user starts a new conversation and selects a different provider
- **THEN** the new conversation stores and uses the newly selected provider

### Requirement: Legacy conversations are backfilled as Mistral
During migration, the system SHALL assign `mistral` to existing advisor conversations that have no provider metadata.

#### Scenario: Migration encounters a legacy conversation
- **WHEN** the migration encounters a conversation without a provider value
- **THEN** the conversation is assigned `mistral` and remains readable in history

### Requirement: Restored messages handle timestamp metadata
The system SHALL record and return a timestamp for newly stored advisor messages and SHALL keep legacy messages without timestamps readable with an explicit unavailable-timestamp fallback.

#### Scenario: New messages are restored
- **WHEN** a conversation containing newly stored messages is loaded
- **THEN** each message's recorded timestamp is available to the history view

#### Scenario: Legacy messages have no timestamp
- **WHEN** a legacy message without a timestamp is loaded
- **THEN** its content remains visible and the client does not fabricate a message time
