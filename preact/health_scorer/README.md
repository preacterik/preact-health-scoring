# End-to-End Documentation: Health Scorer Module

This document provides a comprehensive overview of the `preact/health_scorer` folder, describing the purpose and interaction of each file, and explaining the end-to-end flow of health and risk factor scoring as implemented in this codebase.

---

## Folder Structure

- `__init__.py`: Marks the folder as a Python package.
- `comorbidity_factor.py`: Calculates comorbidity-related risk factors.
- `db.py`: Handles database access and retrieval of survey responses and lookup tables.
- `health_factor.py`: Calculates positive health factors (e.g., income, education, exercise, nutrition, sleep, immune system, mental health).
- `health_scorer.py`: Orchestrates the overall health scoring process, combining risk and health factors.
- `risk_factor.py`: Calculates risk factors from survey responses, including substance use, BMI, family history, and more.
- `utils.py`: Utility functions for scoring and aggregation.
- `database/`: Contains SQL backup files for various database schemas (not directly used in scoring logic).

---

## End-to-End Flow

### 1. Data Ingestion and Preparation
- **db.py**
  - Provides functions to fetch the latest survey responses and lookup tables from the database.
  - Ensures that all mappings (question IDs, options, risk lookups) are up-to-date and DB-driven.

### 2. Scoring Components
- **risk_factor.py**
  - Defines `RiskFactorScorer`, which:
    - Maps survey responses to numeric question keys using DB-driven mappings.
    - Calculates risk for each domain (alcohol, smoking, drugs, BMI, etc.) using modular, robust methods.
    - Detects which risks are present for the individual and computes a risk value for each.
    - Uses the individual's age (in days) to select the correct risk/age factors from the lookup table.
    - Aggregates all detected risks into a total risk score.
- **health_factor.py**
  - Defines `HealthFactorScorer`, which:
    - Calculates positive health factors (income, education, exercise, nutrition, sleep, immune system, mental health) from survey responses.
    - Uses similar DB-driven mappings and modular methods as `RiskFactorScorer`.
    - Aggregates all positive health factors into a total health score.
- **comorbidity_factor.py**
  - Defines `ComorbidityFactorScorer`, which:
    - Calculates additional risk based on comorbid conditions and family history.
    - Uses modular methods and DB-driven mappings.

### 3. Orchestration
- **health_scorer.py**
  - Coordinates the overall health scoring process:
    - Instantiates the risk, health, and comorbidity scorers.
    - Fetches all required mappings and lookup tables from the database (via `db.py`).
    - **CRITICAL EXECUTION ORDER**:
      1. Health factors scored first
      2. **Comorbidity factors scored second** (parses family history, stores condition keys)
      3. **Risk factors scored third** (uses family history condition keys for genetic risk scoring)
    - Aggregates the results into a final health score, combining positive health factors, risk factors (including WHO risk factors from health conditions), and comorbidity adjustments.

### 4. Utilities
- **utils.py**
  - Provides helper functions for common calculations, normalization, and aggregation used by the scorers.

---

## Database Schema

The database schema and initialization files are located in `/database/` at the project root. See [database/README.md](../../database/README.md) for details.

---

## Scientific/Mathematical Details

- See `RISK_SCORING_DOCUMENTATION.md` for a detailed breakdown of the mathematical and scientific logic behind each risk and health factor calculation.
- All scoring is modular, DB-driven, and robust, ensuring maintainability and adaptability to new risk domains or scoring changes.

---

## Mathematical Equations (LaTeX)

### 1. Overall Health Scoring
Let $H$ be the health factor score, $R$ the risk factor score, $C$ the comorbidity score. The overall health score $S$ is:

$$
S = H - R - C
$$

Where:
- $H$ is calculated as described in HEALTH_SCORING_DOCUMENTATION.md
- $R$ is calculated as described in RISK_SCORING_DOCUMENTATION.md
- $C$ is calculated as described in COMORBIDITY_SCORING_DOCUMENTATION.md

The aggregation and weighting may be adjusted as needed in the code.

---

## Summary Table: File Responsibilities

| File                      | Purpose                                                                 |
|---------------------------|-------------------------------------------------------------------------|
| __init__.py               | Package marker                                                          |
| comorbidity_factor.py     | Comorbidity risk scoring                                                |
| db.py                     | Database access, fetches responses and lookups                          |
| health_factor.py          | Positive health factor scoring                                          |
| health_scorer.py          | Orchestrates overall health scoring                                     |
| risk_factor.py            | Risk factor scoring (alcohol, smoking, drugs, BMI, etc.)                |
| utils.py                  | Utility functions for scoring                                           |
| database/                 | SQL backups for database schemas                                        |

---

## End-to-End Example

1. **Survey data** is collected and stored in the database.
2. **db.py** fetches the latest responses and lookup tables.
3. **health_scorer.py** orchestrates the scoring:
    - Calls `RiskFactorScorer` (risk_factor.py) for risk domains.
    - Calls `HealthFactorScorer` (health_factor.py) for positive health domains.
    - Calls `ComorbidityFactorScorer` (comorbidity_factor.py) for comorbidity risks.
    - Uses `utils.py` for shared calculations.
4. **Final health score** is produced, combining all factors.

For further details, see the code and documentation in each file within `preact/health_scorer/`.
