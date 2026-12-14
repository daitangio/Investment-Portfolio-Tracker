# Spec Delta

## ADDED Requirements

### Requirement: Trade import flags Italian government bonds
When an Intesa Sanpaolo trade-confirmation PDF is imported and the resolved asset is a BOND whose description matches Italian government bond naming (BTP, BOT, CCT, CCTeu, BTP Italia, BTP Valore, BTP Più, or equivalent Ministry-of-Economy retail/government issues), the system SHALL set `assets.is_government_bond = true` on the created or reused Asset. BOND assets whose description does not match SHALL get `is_government_bond = false`, and non-BOND assets SHALL be left unchanged.

#### Scenario: BTP buy sets the flag
- **WHEN** a "CONFERMA OPERAZIONI IN TITOLI" PDF for an ACQUISTO of ISIN IT0005622128 described as "BTP ..." is imported
- **THEN** the asset with ISIN IT0005622128 has `is_government_bond = true`

#### Scenario: Corporate bond does not set the flag
- **WHEN** a PDF for a corporate bond (description without government-bond markers) is imported
- **THEN** the asset has `is_government_bond = false`

#### Scenario: ETF import leaves the flag untouched
- **WHEN** an ETF trade is imported
- **THEN** the ETF asset's `is_government_bond` is unchanged (default false)
