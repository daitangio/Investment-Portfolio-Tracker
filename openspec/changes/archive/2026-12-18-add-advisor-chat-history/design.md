# Design

## Context

See `proposal.md` for the motivation and `specs/ai-advisor/spec.md` for the behavior contract.

The backend already has an `AdvisorConversation` model with a JSONB `messages` list and owner-scoped session list/load/delete routes. `AIAdvisorService.chat()` loads or creates a conversation, sends its plain-text messages to the selected LLM, and commits the completed turn. The advisor page currently duplicates the visible conversation in local React state and only retains the returned session ID until reload.

The table is currently created by startup `Base.metadata.create_all`; no Alembic migration for it exists. Existing message JSON contains role/content only, and the conversation has no provider field. The frontend uses TanStack Query and an axios client with JWT authentication.

## Goals / Non-Goals

**Goals:**

- Make the server conversation the durable source of truth for advisor history.
- Add a compact history browser beside the existing advisor chat, with automatic latest-session restoration.
- Add conversation-scoped provider persistence and enforce it at the API boundary.
- Preserve readability of existing JSONB conversations while adding metadata for new messages.
- Provide a migration and tests that cover both fresh and already-initialized databases.

**Non-Goals:**

- A normalized advisor-message table or a new chat storage service.
- Conversation renaming, automatic retention/deletion policies, or history pagination beyond the existing 50-session listing cap.
- Changes to the streaming endpoint, token-usage reporting, or the multi-agent analysis pipeline.
- Cross-tab conflict resolution for simultaneous writes to the same conversation; the initial UI permits one pending send per page.

## Decisions

### 1. Retain JSONB conversations and add one provider column

Keep `AdvisorConversation.messages` as the message store. Add a non-null `provider` string column with `mistral` as the migration/default value. New conversations store the provider selected on their first request; existing conversations retain their stored provider.

This avoids a larger schema change and preserves the project's compact storage approach. A separate message table was considered but rejected because it adds migration, querying, and ORM complexity without a requirement that needs per-message queries.

The history summary and message-load response will expose the conversation provider so the frontend can render it and lock the selector for an active conversation. New message JSON entries will include an ISO UTC `created_at` value; old entries may omit it.

### 2. Make the backend authoritative for session and provider behavior

`POST /api/v1/advisor/chat` will distinguish new and existing sessions:

- No `session_id`: create a conversation using the request provider, or `mistral` when omitted.
- Valid `session_id`: load only the owner's conversation; use its stored provider when the request omits `provider`.
- Unknown or inaccessible `session_id`: return 404 rather than silently creating a replacement conversation.
- A supplied provider different from the stored provider: return 409 Conflict and do not call the LLM or modify the conversation.

Only a successfully completed user/assistant turn is committed. The existing title-from-first-message behavior remains. The service should assign a new messages list rather than mutate the JSONB list in place so SQLAlchemy tracks the change.

`GET /sessions` retains the current owner filter, newest-first ordering, and 50-item cap, with provider added to its summary. `GET /sessions/{id}/messages` returns the session provider and role/content/optional-timestamp messages. `DELETE /sessions/{id}` retains owner-scoped 404 behavior.

### 3. Use server queries as the frontend history source of truth

Extend the advisor hook/page with TanStack Query queries and mutations for sessions, messages, chat, and deletion. Use stable keys such as `["advisor", "sessions"]` and `["advisor", "sessions", sessionId, "messages"]`.

The page keeps only UI state: the active session ID, composer text, pending/error state, and the provider for a new chat. On initial load, it selects the first session returned by the newest-first list and enables the corresponding messages query. If the list is empty, it shows the current empty state without creating a server row.

Selecting a history item changes the active ID and loads its messages. New Chat clears the active ID and unlocks the provider selector; it does not delete the previous conversation. Delete requires confirmation, invalidates the session list, and clears the active selection if the deleted session was active.

After a successful chat mutation, invalidate the session list and active messages query, then adopt the returned session ID. A pending user message may be shown optimistically, but a failed request must be reconciled so it is not presented as persisted history. Restored messages use their optional timestamp; unavailable legacy timestamps are hidden rather than fabricated. The provider label comes from the active conversation, not from browser-local message state.

### 4. Lock provider selection for an existing conversation

The provider selector remains available for a new chat. Once a conversation is active, its stored provider is displayed and the selector is disabled, with an explanation that changing provider requires New Chat. The backend still enforces the rule for direct API callers.

This intentionally changes the current mid-conversation provider-switching behavior. The alternative of storing provider per message was considered but rejected by the confirmed product decision.

## Risks / Trade-offs

- [Databases may already contain an `advisor_conversations` table created outside Alembic] -> Use an inspection-based, idempotent migration and test both fresh and pre-existing database paths.
- [Backfilling every legacy conversation as Mistral can mislabel historical answers] -> Record this as the explicitly accepted compatibility trade-off; do not claim per-message provider history for legacy rows.
- [JSONB read-modify-write can lose turns if two clients write the same session concurrently] -> Prevent concurrent sends in the page and document the single-writer limitation; do not hold a database row lock during a slow LLM call. Add optimistic versioning later if cross-tab writing becomes a requirement.
- [Legacy messages have no timestamps] -> Treat metadata as optional on reads and hide unavailable times instead of inventing values.
- [Provider enforcement is a breaking API change] -> Return a clear 409 response, disable the conflicting UI action, and call out the New Chat workaround in release notes.
- [The initial history list is capped at 50] -> Keep the cap explicit in the UI/API behavior; pagination is a separate future change.

## Migration Plan

1. Add an Alembic migration that inspects the database before altering it. On a fresh database, create the advisor conversation table with the provider column. On an existing startup-created table, add the column if absent, backfill null/empty values to `mistral`, and then apply the intended default/not-null constraint. Do not rewrite or discard existing message JSON.
2. Deploy the backend migration and backend API together with the frontend that understands conversation-scoped providers. Verify the migration on a copy of an existing database before deploying to a shared environment.
3. Verify fresh setup, upgrade/backfill, owner isolation, automatic restoration, continuation, provider mismatch rejection, deletion, and legacy-message rendering.
4. Application rollback to the previous frontend/backend is safe while the extra column remains because the old code ignores it. A database downgrade may remove the provider column but must not drop conversations or messages; perform that only after confirming provider metadata is no longer needed.
