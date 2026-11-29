# Spec Delta

## ADDED Requirements

### Requirement: Snapshot import flags Italian government bonds
When an Intesa Sanpaolo patrimonio snapshot row is classified as a BOND and its description matches Italian government bond naming (BTP, BOT, CCT, CCTeu, BTP Italia, BTP Valore, BTP Più, or equivalent), the system SHALL set `assets.is_government_bond = true` on the created or reused Asset. Non-matching BOND rows SHALL get `is_government_bond = false`; non-BOND rows SHALL be left unchanged.

#### Scenario: BTP holding in patrimonio sets the flag
- **WHEN** a patrimonio.xlsx containing a "BTP TF 3,85% 01SET31" row is confirmed
- **THEN** the asset for that row's ISIN has `is_government_bond = true`

#### Scenario: Existing flag is updated on re-import
- **WHEN** a patrimonio row for an asset previously flagged `is_government_bond = true` is re-confirmed with a matching description
- **THEN** the flag remains true; a corporate bond row re-confirmed sets it false only when the description no longer matches
