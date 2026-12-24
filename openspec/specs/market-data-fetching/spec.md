# market-data-fetching Specification

## Purpose

Defines how the backend talks to external price and exchange-rate providers so that portfolio pages load quickly without overloading providers or leaking connections.

## Requirements

### Requirement: Holdings are priced concurrently
The system SHALL request prices that are not cached concurrently, with at most 6 holdings in progress per portfolio request. Of these, at most 2 SHALL be requesting a price page from Borsa Italiana at the same time.

#### Scenario: Several uncached holdings
- **WHEN** a portfolio with 12 uncached holdings, none of them priced from Borsa Italiana, is priced and each provider call takes one second
- **THEN** pricing takes about two seconds rather than twelve

#### Scenario: Holdings priced from Borsa Italiana
- **WHEN** a portfolio with 12 uncached bonds, funds and Italian shares is priced
- **THEN** never more than 2 Borsa Italiana price pages are requested at the same time

#### Scenario: Borsa Italiana refuses a request
- **WHEN** Borsa Italiana answers one request with HTTP 429
- **THEN** that holding uses the existing fallbacks and the other holdings are still priced

#### Scenario: One provider call fails
- **WHEN** the price of one holding cannot be fetched
- **THEN** the other holdings are still priced and the existing stored-price fallback applies to the failed one

### Requirement: Example provider keys count as not configured
The system SHALL treat provider keys left at their `.env.example` values as missing and SHALL NOT call the provider with them.

#### Scenario: Example Polygon key
- **WHEN** a price is requested while the Polygon key still has its example value
- **THEN** Polygon is not called and the next provider is used

### Requirement: Provider connections are reused and released
API requests SHALL reuse connections to price and exchange-rate providers, and the backend SHALL close them at shutdown.

#### Scenario: Repeated requests
- **WHEN** the portfolio summary is requested 50 times
- **THEN** the number of open provider connections does not grow with the number of requests

#### Scenario: Shutdown
- **WHEN** the backend stops
- **THEN** all provider connections are closed without warnings about unclosed clients
