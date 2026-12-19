# Proposal

## Why

AI Advisor answers are returned as markdown (the backend system prompt instructs the LLM to use headings, bullets, bold, and it injects a markdown holdings table into context), but the frontend renders them with a hand-rolled line-by-line parser that does not understand tables, links, code, or lists. Tables collapse into raw `| A | B |` text and links are not clickable, so the advisor's quantitative output is hard to read. A real markdown renderer fixes this and removes ~40 lines of fragile parsing code.

## What Changes

- Replace the hand-rolled `FormattedContent` parser in the advisor chat bubble with a real markdown renderer (`react-markdown` + `remark-gfm`).
- Advisor answers render GitHub-flavored markdown: tables, clickable links, inline/code blocks, ordered and unordered lists, blockquotes, strikethrough.
- The mandatory disclaimer line (`_This analysis is for informational purposes only..._`) keeps a visually distinct muted-italic style via a small component override.
- **Removal**: the entire `FormattedContent` function and its line-splitting logic are deleted.
- Scope is the advisor chat bubble only (`frontend/src/app/dashboard/advisor/page.tsx`). No backend change.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ai-advisor`: add a requirement that advisor answers are rendered as formatted markdown (tables, links, lists, code) in the chat view, replacing the current plain-text line parser.

## Impact

- **Frontend**: `frontend/src/app/dashboard/advisor/page.tsx` (delete `FormattedContent`, render via `react-markdown`).
- **Dependencies**: add `react-markdown` and `remark-gfm` to `frontend/package.json`.
- **Specs**: delta to `openspec/specs/ai-advisor/spec.md`.
- No backend, API, or database changes.
