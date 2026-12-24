# Spec Delta

## ADDED Requirements

### Requirement: Advisor chat reports provider failures
When the AI provider cannot answer, the chat endpoint SHALL return a readable reason: HTTP 400 for an unknown provider or a missing key, HTTP 502 for a provider error or failed connection, and HTTP 504 for a timeout.

#### Scenario: Key not configured
- **WHEN** a user chats with a provider that has no API key
- **THEN** the response is HTTP 400 and says which key is missing

#### Scenario: Provider is rate limited
- **WHEN** the provider answers with a rate limit error
- **THEN** the response is HTTP 502 and the message mentions rate limiting

#### Scenario: Provider does not answer in time
- **WHEN** the provider request times out
- **THEN** the response is HTTP 504 and suggests trying again

#### Scenario: Provider cannot be reached
- **WHEN** the connection to the provider fails
- **THEN** the response is HTTP 502 and does not reveal API keys or internal addresses

### Requirement: Failed turns are not saved
A chat turn that ends in a provider failure SHALL NOT create a conversation or change an existing one.

#### Scenario: First message fails
- **WHEN** the first message of a new conversation fails
- **THEN** no conversation appears in the history

#### Scenario: Later message fails
- **WHEN** a message in an existing conversation fails
- **THEN** its stored messages are unchanged and the user can retry
