# Tasks

## 1. Dependencies

- [x] 1.1 Add `react-markdown` and `remark-gfm` to `frontend/package.json` and verify install succeeds (`make install` or `npm install` in `frontend/`)

## 2. Markdown rendering

- [x] 2.1 In `frontend/src/app/dashboard/advisor/page.tsx`, replace the `FormattedContent` parser with `ReactMarkdown` + `remarkGfm` rendering `message.content` (delete the old `FormattedContent` function entirely) and verify `make type-check` passes
- [x] 2.2 Add a Tailwind `components` map for markdown elements (table/thead/tbody/tr/th/td, a, code, pre, ul, ol, li, h1-h4, blockquote, em) matching the dark theme, including a muted-italic override for the `_..._` disclaimer, and verify a table, a link, a list, and the disclaimer each render as structured/distinct elements in the advisor chat (visual check)
- [x] 2.3 Override the `img` component to render a placeholder (block tracking pixels) and verify an image in markdown does not load (visual/network check)
- [x] 2.4 Render only assistant messages as markdown; render user messages as plain text and verify a user message containing markdown stays literal (visual check)
- [x] 2.5 Add `target="_blank" rel="noopener noreferrer"` to the `a` override and verify external links open safely (visual check)

## 3. Integration verification

- [x] 3.1 Run frontend `make type-check` and `make build` and confirm both pass
- [x] 3.2 End-to-end: send an advisor message that returns a markdown table and a link and confirm both render formatted (not raw pipe/text) in the chat bubble
