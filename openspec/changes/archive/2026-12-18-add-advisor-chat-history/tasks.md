# Tasks

## 1. Backend persistence and API

- [x] 1.1 Add the conversation provider field to the advisor model and create an inspection-based Alembic migration for both fresh databases and existing startup-created tables, backfilling legacy rows to `mistral`; verify the migration preserves existing messages and produces the expected provider values on both database paths.
- [x] 1.2 Update advisor chat/service schemas and persistence logic for owner-scoped session lookup, stored-provider selection, 404 unknown sessions, 409 provider mismatches, successful-turn commits, and optional UTC message timestamps; verify focused service/router tests cover new, continued, invalid, and mismatched requests.
- [x] 1.3 Extend session list/message responses with provider and timestamp metadata while preserving legacy message readability, and verify owner-scoped list/load/delete behavior with backend tests.
- [x] 1.4 Add focused advisor persistence tests in `backend/tests` and run `cd backend && ../.venv/bin/python -m pytest tests/test_advisor_history.py tests/test_advisor_migration.py -q`; verify all new tests pass.
- [x] 1.5 Document the migration and the breaking conversation-scoped provider behavior, including the New Chat workaround and rollback caveat; verify the documented commands and behavior match the implementation.

## 2. Frontend history and restoration

- [x] 2.1 Extend the advisor hook and types with typed session list, message load, chat, and delete operations using TanStack Query keys and invalidation; verify `make type-check` passes and the hook exposes the data needed by the page.
- [x] 2.2 Add the history panel, latest-session auto-selection, message restoration, conversation switching, New Chat, and confirmed deletion to the advisor page; verify in the browser that a reload restores the latest chat and selecting another session loads its messages.
- [x] 2.3 Derive the active provider from the saved conversation, disable provider switching for existing chats, and reconcile pending/failed optimistic messages with server history; verify a provider mismatch is not sent, a different provider works only in a new chat, and a failed send is not shown as saved history.
- [x] 2.4 Run `make type-check` after the page changes and verify the restored legacy-message state hides unavailable timestamps without hiding message content.

## 3. Integration verification

- [x] 3.1 Run `make test` and `make type-check`; verify the complete backend suite and frontend type check pass without regressions.
- [x] 3.2 Exercise the end-to-end flow with at least two conversations and two users; verify automatic latest restoration, continuation in the same session, owner isolation, provider enforcement, deletion, and legacy backfill behavior against the running app.
- [x] 3.3 Human task: test drive implementation before commit
