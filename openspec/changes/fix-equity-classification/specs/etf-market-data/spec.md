# Spec Delta

## ADDED Requirements

### Requirement: Daily refresh spaces out its requests
The daily price refresh SHALL process assets one at a time with a pause of at least one second between them. When Borsa Italiana refuses a request as too frequent (HTTP 429), the refresh SHALL wait and retry it once before using a fallback source or skipping the asset.

#### Scenario: Refused once
- **WHEN** Borsa Italiana answers the first request for an ETF with HTTP 429 and the retry succeeds
- **THEN** the closing price of that ETF is stored

#### Scenario: Refused twice
- **WHEN** the retry is also refused
- **THEN** the asset is skipped or priced by its existing fallback, the log names it, and the remaining assets are still processed
