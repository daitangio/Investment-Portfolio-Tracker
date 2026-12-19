# Spec Delta

## ADDED Requirements

### Requirement: Advisor answers render as formatted markdown
The system SHALL render advisor answer content as GitHub-flavored markdown in the chat view — including tables, links, lists, and code — rather than as plain unformatted text.

#### Scenario: Markdown table renders as a table
- **WHEN** an advisor answer contains a markdown table (pipe-delimited rows with a header separator)
- **THEN** the chat bubble displays it as a structured table with header row and aligned columns, not as raw `| ... |` text

#### Scenario: Markdown link renders as clickable anchor
- **WHEN** an advisor answer contains a markdown link of the form `[text](url)`
- **THEN** the chat bubble displays it as a clickable anchor showing `text` that navigates to `url`

#### Scenario: Lists and code render as structured elements
- **WHEN** an advisor answer contains ordered/unordered lists or inline/fenced code
- **THEN** the chat bubble displays them as structured list and code elements rather than literal marker characters

### Requirement: Mandatory disclaimer keeps a distinct style
The system SHALL render the mandated informational-purpose disclaimer line (the italic `_This analysis is for informational purposes only..._` sentence the backend instructs the LLM to append) with a visually distinct muted-italic style that sets it apart from body text.

#### Scenario: Disclaimer appears visually distinct
- **WHEN** an advisor answer ends with the informational-purpose disclaimer line
- **THEN** the disclaimer is displayed in italic and a muted color, visually distinct from the surrounding answer text
