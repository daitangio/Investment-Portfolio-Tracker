# Proposal

## Why

Advisor conversations are already written to the server, but the frontend keeps the visible chat and session ID only in React state. Reloading therefore appears to erase the conversation and can lead to multiple server-side sessions for what the user experiences as one chat. The advisor needs a durable, browsable history that can be resumed after reloads and across sessions.

## What Changes

- Add a conversation history browser to the advisor page, including saved-session selection, message restoration, continuing a conversation, starting a new chat, and deleting a conversation.
- Automatically restore the most recent conversation when the advisor page opens; show an empty composer when no conversations exist.
- Make the AI provider a property of each conversation. An existing conversation keeps its provider, and changing provider requires starting a new conversation; the backend must not silently switch providers for an existing session. **BREAKING**: the current per-request provider switching behavior within a conversation is removed.
- Backfill existing conversations without provider metadata as `mistral`, as explicitly chosen for this change.
- Preserve the existing server-side conversation storage and expose the message metadata needed to render restored history, including timestamps for newly stored messages with a fallback for legacy messages.
- Add versioned database migration coverage and backend/frontend verification for persistence, restoration, ownership, provider enforcement, and deletion.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ai-advisor`: add durable conversation history, restoration and continuation requirements, and define conversation-scoped provider behavior.

## Impact

- Frontend: `frontend/src/app/dashboard/advisor/page.tsx`, `frontend/src/lib/hooks/useAdvisorChat.ts`, and related advisor UI/types.
- Backend: `backend/routers/advisor.py`, `backend/services/ai_advisor_service.py`, `backend/shared/models.py`, and advisor API schemas.
- Database: a new Alembic migration for advisor conversation persistence/provider metadata, accounting for databases where the table was already created at startup.
- APIs: `POST /api/v1/advisor/chat`, `GET /api/v1/advisor/sessions`, `GET /api/v1/advisor/sessions/{session_id}/messages`, and `DELETE /api/v1/advisor/sessions/{session_id}`.
- Tests: backend advisor service/router coverage and frontend type checking; no new runtime dependency is expected.
