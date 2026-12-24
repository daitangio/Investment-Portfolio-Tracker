# Spec Delta

## Purpose

Prices Italian shares held through Intesa Sanpaolo by their ISIN, live, historically and once a day, so that they are valued at current market prices instead of the last imported snapshot.

## ADDED Requirements

### Requirement: Live price of Italian shares by ISIN
The system SHALL price an EQUITY asset in EUR whose symbol is an Italian ISIN from its Borsa Italiana share page first, in EUR per share, without dividing by 100. If no price is available there, the existing providers and then the newest stored price SHALL be used.

#### Scenario: Share priced per unit
- **WHEN** a live price is requested for IT0003128367 (ENEL) and its share page shows 10.078
- **THEN** the returned price is 10.078, not 0.10078

#### Scenario: Page is not available
- **WHEN** the share page redirects elsewhere, is refused, or shows no price
- **THEN** no price is taken from it and the existing providers and stored price are used

#### Scenario: Other shares are unaffected
- **WHEN** a price is requested for AAPL in USD or CBA in AUD
- **THEN** the Borsa Italiana share page is not requested

### Requirement: Price history of Italian shares
The system SHALL read daily history for these shares from the Borsa Italiana chart service first, in EUR per share, and fall back to the existing providers when it returns nothing.

#### Scenario: History per unit
- **WHEN** history is requested for ENEL and the chart service reports closes of 9.995 and 10.078
- **THEN** the returned closes are 9.995 and 10.078

### Requirement: Daily close of Italian shares is stored
The daily price refresh SHALL store one closing price per share and trading day, dated with the trading day reported by Borsa Italiana. It SHALL NOT store the current day's price before 18:00 Italian time, and SHALL NOT look for shares on the ETF pages.

#### Scenario: New close
- **WHEN** the refresh runs on 2026-12-24 at 10:00 and the newest completed trading day is 2026-12-23 with a close of 10.078
- **THEN** a EUR closing price of 10.078 dated 2026-12-23 is stored

#### Scenario: Repeated run
- **WHEN** the refresh runs again for the same trading day
- **THEN** no duplicate price is stored

#### Scenario: Market still open
- **WHEN** the newest entry is dated today and it is before 18:00 in Italy
- **THEN** the previous trading day's close is used instead
