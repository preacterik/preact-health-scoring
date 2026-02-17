# Comorbidity Factor Scoring Documentation

## Overview
This document details the comorbidity scoring logic as implemented in `preact/health_scorer/comorbidity_factor.py`.

The system uses the **Charlson Comorbidity Index (CCI)** to assess chronic disease burden and applies a nonlinear penalty model to health scoring.

---

## Technical Details

### 1. Data Ingestion
- Survey responses and family history are provided as dictionaries, mapped by question key.
- The scorer uses DB-driven mappings from `dim_health_conditions` table.
- **Age 0 (infants)**: Automatically skips comorbidity assessment assuming no chronic conditions.

### 2. Modular Components

#### a. Condition Scoring (`_score_conditions`)
- Uses **Charlson Comorbidity Index** weights (0-6) from database.
- Each present condition contributes its Charlson weight × multiplier (default 1.0).
- Conditions without Charlson weights (e.g., mental health) are tracked but don't contribute to raw Charlson score.
- The multiplier can be adjusted for severity or importance.

#### b. Family History Scoring (`_score_family_history`)
- **Deduplication**: Multiple family members with same condition = ONE condition (strong genetic signal).
- Example: "Father + Mother both have hypertension" counts as hypertension once, not twice.
- Each unique condition contributes: (Charlson weight or 1.0) × family_weight (0.1) × multiplier (0.1).
- Only conditions with `has_genetic_component=TRUE` are scored.
- **Legacy Text Format Support**: Parses test data like "Aunt - arthritis; mother - Hugh blood pressure".
- Handles spelling corrections and fuzzy matching automatically.

### 3. Aggregation
- The total comorbidity factor score is the sum of the condition and family history scores.

---

## Scientific/Mathematical Details
- Each comorbid condition and family history entry is treated as an independent risk contributor.
- The scoring is modular, so weights can be adjusted as new evidence emerges.

---

## Mathematical Equations (LaTeX)

### 1. Charlson Comorbidity Index Scoring
For a set of user conditions $C$ with each condition $c_i$ having Charlson weight $w_i$:

$$
\text{Raw Charlson Score} = \sum_{i=1}^{N} w_i \cdot m
$$
where $w_i \in [0, 6]$ from Charlson Comorbidity Index, and $m$ is multiplier (default 1.0).

### 2. Family History Scoring (Deduplicated)
For a set of **unique** family conditions $F$ with each condition $f_j$ having weight $w_j$ and family risk weight $r_j$:

$$
\text{Family History Score} = \sum_{j \in \text{unique}(F)} \max(w_j, 1.0) \cdot r_j \cdot m_{fh}
$$
where:
- $\text{unique}(F)$ = deduplicated set (multiple family members with same condition counted once)
- $r_j$ = family_risk_weight (default 0.1)
- $m_{fh}$ = family multiplier (default 0.1)
- Only conditions with `has_genetic_component=TRUE` are included

### 3. Total Raw Charlson Points
$$
\text{Total Charlson} = \text{Raw Charlson Score} + \text{Family History Score}
$$

### 4. Comorbidity Factor Derivation
The final comorbidity factor uses a bounded nonlinear model:

$$
\text{Comorbidity Baseline} = \begin{cases} 
0.15 & \text{if Total Charlson} > 0 \\
0 & \text{otherwise}
\end{cases}
$$

$$
\text{Capped Charlson} = \min(\text{Total Charlson}, 6)
$$

$$
\text{Normalized} = \frac{\ln(1 + \text{Capped Charlson})}{\ln(1 + 6)}
$$

$$
\text{Charlson Modifier} = \max\left(1 - 0.35 \cdot \text{Normalized}, 0.65\right)
$$

$$
\text{Comorbidity Factor} = \text{Comorbidity Baseline} \times \text{Charlson Modifier}
$$

### 5. Age 0 Special Case
$$
\text{Comorbidity Factor}_{\text{age}=0} = 0
$$
Infants are assumed to have no chronic comorbidities unless explicitly specified.

---

For further details, see the implementation in `preact/health_scorer/comorbidity_factor.py`.
