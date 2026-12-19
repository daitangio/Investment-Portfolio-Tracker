# Design

## Context

The advisor chat bubble (`frontend/src/app/dashboard/advisor/page.tsx`) renders answer content through `FormattedContent`, a hand-rolled parser that splits on `\n` and pattern-matches each line. It handles headings, simple bullets, and `**bold**`, but not tables, links, code, or lists. The backend (`ai_advisor_service.py`) instructs the LLM to use markdown and injects a markdown holdings table into context, so answers routinely contain constructs the parser cannot render. See proposal.md for motivation and the spec delta for required behavior.

## Goals / Non-Goals

**Goals:**
- Render advisor answers as correct GitHub-flavored markdown (tables, links, lists, code).
- Remove the hand-rolled `FormattedContent` parser entirely.
- Keep the mandated disclaimer visually distinct.

**Non-Goals:**
- No backend or prompt changes.
- No markdown rendering outside the advisor chat bubble (e.g. asset analysis view is out of scope).
- No streaming/token-by-token rendering.

## Decisions

**Use `react-markdown` + `remark-gfm` (chosen) over `marked` + `DOMPurify` and over extending `FormattedContent`.**
- `react-markdown` parses markdown into React elements — no `dangerouslySetInnerHTML`, so no XSS surface and no sanitizer dependency. `remark-gfm` adds tables, strikethrough, task lists, and autolink literals.
- `marked` + `DOMPurify` was rejected: it requires `dangerouslySetInnerHTML` plus a sanitizer to be safe, adding risk without saving dependencies.
- Extending `FormattedContent` was rejected: it grows a bespoke parser that will never cover all markdown and keeps fragile code the project wants to delete.

**Style via the `components` prop map with Tailwind classes.** Each markdown element (`table`, `a`, `code`, `ul`, `h3`, etc.) maps to a Tailwind-styled JSX element, matching the app's existing dark theme. This keeps styling co-located and avoids a separate CSS file.

**Disclaimer override via `components`.** The `_..._` disclaimer parses to `<em>`; a small `em` override (or a targeted check) applies the muted-italic style so the mandated disclaimer stays visually distinct.

## Risks / Trade-offs

- [Bundle size grows by ~2 dependencies] → Both are small, tree-shakeable, and standard in the Next/React ecosystem; acceptable for correct rendering.
- [LLM emits malformed markdown] → `react-markdown` degrades gracefully (renders best-effort); no crash.
- [XSS via markdown] → See the Security section below: raw HTML and `javascript:` URLs are blocked by default, and the residual risks (tracking pixels, phishing) are mitigated there.

## Security

Advisor answers are LLM-generated markdown, persisted server-side (`advisor_conversations`) and re-rendered on every reload, so the renderer is a security boundary, not just a formatting choice.

**Threat model.** Attacker-influenced content can reach the markdown via (a) the user's own chat message and (b) the asset `symbol` field (CSV import or market-data feed), which is injected into the LLM context and may be echoed into the reply. The asset `name` field does not reach the advisor context today. Because messages are stored, any malicious payload is persisted and re-fires on reload.

**Blocked by default (`react-markdown`).** Raw HTML (`<script>`, event handlers) is rendered as inert text, and `javascript:`/`data:` URLs are neutralized by the default `urlTransform` (allowlist: http, https, irc, ircs, mailto, xmpp, relative). No `dangerouslySetInnerHTML` is used.

**Constraints (must hold).**
- Do NOT add `rehype-raw` — it re-opens the raw-HTML XSS surface.
- Do NOT override `urlTransform` with a permissive function — it would re-allow `javascript:` links.

**Residual risks → mitigations.**
- [Tracking pixel / data exfil via `![](https://…)`; `<img>` renders by default] → Block images: override the `img` component to render a placeholder. Advisor replies rarely need images.
- [Phishing link `[x](https://evil.com)`; allowed protocol] → Link hygiene: `target="_blank" rel="noopener noreferrer"` on the `a` override. Full prevention is not feasible; residual risk is user awareness.
- [Prompt injection via `symbol` echoed by the LLM] → Code execution is already blocked by the defaults above; residual impact is limited to phishing/tracking, mitigated as above.
- [User messages rendered as markdown — self-XSS surface and mangled input] → Render only assistant messages as markdown; render user messages as plain text.

**Defense-in-depth (follow-up, out of scope here).** No Content-Security-Policy header is set today. A CSP (e.g. `img-src 'self' data:`) would let the browser refuse outbound requests even if the renderer regresses. Track as a separate follow-up.
