# Health Factor Scoring Documentation

## Overview
This document describes the logic and modular components of the health factor scoring system as implemented in `preact/health_scorer/health_factor.py`.

---

## Technical Details

### 1. Data Ingestion
- Survey responses are provided as a dictionary, with each logical question ID mapped to a numeric key.
- The scorer uses DB-driven mappings for question IDs and accepted responses.

### 2. Modular Components

#### a. Income (`_income`)
- Extracts income response and maps it to a numeric value.
- Higher income brackets yield higher health factor scores.

#### b. Education (`_education`)
- Extracts education level and maps to a numeric value.
- Higher education levels yield higher health factor scores.

#### c. Exercise (`_exercise`)
- Calculates weekly exercise hours from frequency and duration responses.
- Uses `_compute_weekly_exercise_hours` and `_parse_exercise_amount` helpers.
- More hours of exercise yield higher scores.

#### d. Sleep (`_sleep`)
- Extracts sleep hours per night.
- Uses `_parse_sleep_amount` to normalize input.
- 7-9 hours is optimal; less or more reduces the score.

#### e. Nutrition (`_nutrition`)
- Extracts responses on fruit/vegetable intake, processed food, and other dietary factors.
- Higher scores for healthy eating patterns.

#### f. Immune System (`_immunesystem`)
- Extracts responses on immune health indicators.
- Higher scores for positive immune health behaviors.

#### g. Mental Health (`_mental_health`)
- Extracts responses on stress, mood, and mental health support.
- Higher scores for positive mental health indicators.

### 3. Aggregation
- Each component returns a numeric score.
- The total health factor score is the sum (or weighted sum) of all components.

---

## Scientific/Mathematical Details
- Each domain is scored based on evidence-based thresholds (e.g., optimal sleep, recommended exercise hours, healthy diet).
- The scoring is modular, so each domain can be updated independently as guidelines evolve.

---

## Mathematical Equations (LaTeX)

### 1. Income, Education, and Domain Scores
For each health domain $d$ (income, education, exercise, sleep, nutrition, immune system, mental health), the score is:

$$
S_d = f_d(\text{responses})
$$
where $f_d$ is the domain-specific scoring function (e.g., mapping income bracket to score).

### 2. Exercise Example
If exercise is calculated as hours per week:
$$
S_{\text{exercise}} = \text{frequency} \times \text{duration}
$$
If exercise is below recommended guidelines, $S_{\text{exercise}} < 1$ (penalized for insufficient activity).

### 3. Sleep Example
If sleep is optimal (7-9 hours):
$$
S_{\text{sleep}} = 1
$$
Otherwise, $S_{\text{sleep}} < 1$ (penalized for too little or too much sleep).

### 4. Total Health Score
The total health factor score is the sum (or weighted sum) of all domain scores:

$$
\text{Health Score} = \sum_{d} w_d S_d
$$
where $w_d$ is the weight for domain $d$ (often $w_d = 1$ for equal weighting).

---

For further details, see the implementation in `preact/health_scorer/health_factor.py`.
