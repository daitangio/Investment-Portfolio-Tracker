# Spec Delta

## ADDED Requirements

### Requirement: Bond page types are tried most likely first
When looking up a bond on Borsa Italiana, the system SHALL try the page type suggested by the asset name first, then the remaining types. It SHALL remember the type that worked for later requests.

#### Scenario: Name matches the page type
- **WHEN** an uncached price is requested for a bond named "BOT ZC SEP27"
- **THEN** the BOT page is requested first and no other page is requested if it has a price

#### Scenario: Abbreviated name points to the wrong type
- **WHEN** a bond named "BTPVAL 27OT31" has no page under the plain BTP type
- **THEN** the remaining types are tried and the price is found under BTP Valore

#### Scenario: Later request for the same bond
- **WHEN** the price of the same bond is requested again after its cached price expired
- **THEN** only the page type that worked before is requested
