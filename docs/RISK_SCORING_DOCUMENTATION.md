# Risk Factor Scoring Documentation

## Technical Overview

### 1. Data Ingestion
- **Survey Data Structure:**
  - Input is a dictionary containing:
    - `risk`: responses to risk-related questions (by question key)
    - `age_days`: individual's age in days
    - `indicators`, `familyhx`, `exercise_score`, `nutrition_score`: additional health data
- **Question Mapping:**
  - Each logical question ID (e.g., 'alcohol', 'smoke') is mapped to a numeric key for efficient lookup.
  - Accepted responses and options for each question are loaded from a DB-driven mapping.

### 2. Risk Domain Calculation
- For each risk domain (alcohol, smoking, drugs, BMI, etc.), a dedicated method extracts and processes the relevant responses:
  - **Alcohol, Smoking, Drugs:**
    - Extracts: current use status, days per week, amount per day, last use date.
    - Frequency (`days per week`) is expected as a numeric value (0–7).
    - Amount is coerced to a numeric value (0–5+).
  - **BMI:**
    - Extracts: height, weight, and units.
    - Converts all values to metric before calculation.
  - **Indicators, Family History, Exercise, Nutrition:**
    - Extracts relevant flags or scores.

### 3. Risk Detection
- Each domain's `_detect_*_risk` method:
  - Calls the calculation method for that domain.
  - If the calculated risk is >0, returns a tuple: (risk_key, risk_value).
  - Otherwise, returns nothing for that domain.
- All detected risks are aggregated into a list.

### 4. Risk Lookup by Age
- For each detected risk, the individual's `age_days` is used to select the correct entry from the `risk_lookup` table.
  - The lookup provides a base `Risk Factor` and `Age Factor` for each risk and age band.

### 5. Final Risk Score Calculation
- For each detected risk:
  - The final contribution is: `Risk Factor * Age Factor * risk_value`.
- The total risk score is the sum of all detected risks' contributions.

---

## Scientific/Mathematical Details

### 1. Scoring Each Question
- **Alcohol, Smoking, Drugs:**
  - If response is "No":
    - Risk = 0
  - If response is "Yes":
    - Risk = (days per week) × (amount per day)
  - If response is "Not currently":
    - Risk = (days per week × amount per day) / (months since last use)
- **BMI:**
  - BMI = weight (kg) / [height (m)]²
  - Risk levels:
    - BMI < 18.5: Underweight (risk = 2)
    - 18.5 ≤ BMI < 25: Normal (risk = 0)
    - 25 ≤ BMI < 30: Overweight (risk = 2)
    - 30 ≤ BMI < 35: Obese I (risk = 5)
    - 35 ≤ BMI < 40: Obese II (risk = 8)
    - BMI ≥ 40: Obese III (risk = 10)
- **Indicators, Family History:**
  - If present, risk is flagged for the corresponding domain.
- **Exercise, Nutrition:**
  - If score < 2, risk is flagged for inactivity or dietary risk.

### 2. Aggregating Detected Risks
- Each detected risk is represented as (risk_key, risk_value).
- Example: ("ALC", 10) for alcohol, ("SMK", 5) for smoking, etc.

### 3. Applying Age Band Factors
- For each detected risk, the individual's age (in days) is used to select the correct row in the `risk_lookup` table.
- The lookup provides:
  - `Risk Factor`: base risk for the domain
  - `Age Factor`: multiplier for the individual's age band

### 4. Calculating the Overall Risk Score
- For each detected risk:
  - Contribution = `Risk Factor * Age Factor * risk_value`
- The overall risk score is the sum of all contributions.

### 5. Example Calculation
Suppose:
- Alcohol: Yes, 3 days/week, 2 drinks/day → risk = 6
- Smoking: Not currently, 2 days/week, 1 pack/day, last used 4 months ago → risk = (2*1)/4 = 0.5
- BMI: 32 (Obese I) → risk = 5
- Age: 45 years (16425 days)
- Lookup for ALC: Risk Factor = 2, Age Factor = 1.1
- Lookup for SMK: Risk Factor = 3, Age Factor = 1.0
- Lookup for BMI: Risk Factor = 1.5, Age Factor = 1.2

Total risk score =
- Alcohol: 2 * 1.1 * 6 = 13.2
- Smoking: 3 * 1.0 * 0.5 = 1.5
- BMI: 1.5 * 1.2 * 5 = 9.0
- **Total = 23.7**

---

## Mathematical Equations (LaTeX)

### 1. Substance Use Risk (Alcohol, Smoking, Drugs)
Let $f$ be days per week, $a$ be amount per day, $m$ be months since last use.

- If "No":
  $$
  R = 0
  $$
- If "Yes":
  $$
  R = f \times a
  $$
- If "Not currently":
  $$
  R = \frac{f \times a}{m}
  $$

### 2. BMI Risk
$$
\text{BMI} = \frac{\text{weight (kg)}}{\text{height (m)}^2}
$$
Risk is assigned by BMI range (see documentation).

### 3. Risk Lookup and Age Factor
For each detected risk $i$:
$$
\text{Risk Score}_i = \text{Risk Factor}_i \times \text{Age Factor}_i \times R_i
$$

### 4. Total Risk Score
$$
\text{Total Risk Score} = \sum_{i} \text{Risk Score}_i
$$

This documentation covers both the technical and scientific/mathematical aspects of the risk factor scoring system. For further details or code references, see the implementation in `preact/health_scorer/risk_factor.py`.
