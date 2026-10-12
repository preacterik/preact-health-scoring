# Health factor (H), v0.2.0

H measures a person's health assets on a 0–1 scale: 0 is no assets, 1 is every component at its
best. It is the weighted sum of eight components, each also on 0–1. Checked line by line against
`preact/health_scorer/v020/health_factor.py` on 2026-10-12.

```latex
H = \sum_{i=1}^{8} w_i \, a_i, \qquad \sum_i w_i = 1, \qquad a_i \in [0, 1]
```

In the model, H sets the linear coefficient `b = β·H`: more assets, steeper early growth and a
later peak.

## Components

| # | Component | Weight | Survey questions | Missing answer |
|---|---|---|---|---|
| a1 | Socioeconomic security | 0.15 | `income`, `finance` | income 0.33, finance 0.5 |
| a2 | Education | 0.10 | `education` | 0.5 |
| a3 | Physical activity | 0.20 | `exercise`, `exercisedayperweek`, `exerciseamount` | 0.0 |
| a4 | Sleep | 0.15 | `sleepamount` | 0.5 |
| a5 | Nutrition | 0.15 | `balanceddiet` | 0.5 |
| a6 | Immune system | 0.10 | `vaccinations`, `allergies` | vaccination 0.65, no allergy penalty |
| a7 | Perceived wellness | 0.10 | `perceivedhealth` (1–5) | rating 3 (0.6) |
| a8 | Mental health | 0.05 | `mentalhealth`, `mentalhealthcondition` | 1.0 |

### a1 Socioeconomic security

The average of an income value and a finance value.

| Answer | Value |
|---|---|
| Active income | 1.0 |
| Income from other (family/friend/etc.) | 0.67 |
| No income | 0.33 |
| I have no financial concerns | 1.0 |
| I have some financial concerns | 0.67 |
| I am very concerned about my finances | 0.33 |

### a2 Education

| Answer | Value |
|---|---|
| PhD/Professional Degree | 1.0 |
| Master's/Post-graduate | 0.83 |
| College/University | 0.67 |
| High School/A levels | 0.50 |
| Middle School/Secondary | 0.33 |
| Elementary/Primary | 0.17 |

### a3 Physical activity

`exercise` = "No" (or no answer) gives 0. Otherwise, weekly hours = days per week × hours per
session, where "Less than 15 minutes" counts as 0.25 h and "More than 2 hours per day" as 2.5 h.

| Weekly hours | Value |
|---|---|
| ≥ 3.5 | 1.0 |
| 2.5 to < 3.5 | 0.83 |
| 1.5 to < 2.5 | 0.67 |
| 0.5 to < 1.5 | 0.50 |
| > 0 to < 0.5 | 0.33 |
| 0 | 0.17 |

"Not currently" keeps 10% of the value (past activity). The WHO recommends 2.5–5 hours a week.

### a4 Sleep

"Less than 3 hours" counts as 1.5 h, "More than 9 hours per day" as 9.5 h.

| Hours a night | Value |
|---|---|
| 8 to 9 | 1.0 |
| 7 to < 8 | 0.95 |
| 6 to < 7 | 0.75 |
| 5 to < 6 | 0.50 |
| 3 to < 5 | 0.25 |
| below 3, or above 9 | 0.10 |

### a5 Nutrition

Balanced diet: Yes 1.0, Unsure 0.6, No 0.3.

### a6 Immune system

Vaccination (Yes 1.0, No 0.3, unanswered 0.65) × allergy modifier (Yes 0.8, otherwise 1.0).

### a7 Perceived wellness

The 1–5 self-rating divided by 5 (so 0.2 to 1.0).

### a8 Mental health

A deficit model: 1.0 minus the condition burden. "No" (or no answer) gives 1.0. For each
condition chosen, burden = prevalence × severity from `common.lookup_mental_health_factor` for
the person's sex. The total is capped at 1.0. "Not currently" keeps 25% of the burden.

```latex
a_8 = \max\left(0,\; 1 - \min\left(1, \sum_k p_k \, s_k\right)\right)
```

## Outputs

`HealthFactorScorer.score()` returns H, a3 and a5 (the risk factor reuses them as inactivity
and diet), the exercise answers (for the BMI athlete check) and every component for
`consumermodel.latent_factors`.

Mental-health figures are matched to the person's sex exactly. Intersex respondents, and those
who didn't answer, get the average of the female and male figures.

## Decisions and history

- **Sleep over 9 hours scores 0.10**, as low as under 3 hours: on average, sleeping more than 9
  hours is at least as much a warning sign for an adult (Erik, 2026-10-12). Revisit the weighting
  once real scores come in.
- **Fixed 2026-10-12 (branch `scoring/fixes-2026-10`):**
  - `exerciseamount` and `sleepamount` are `integer` questions, and non-numeric answers used to
    be dropped before scoring. "0.25", "0.5", "Less than 15 minutes" and "More than 2 hours per
    day" scored as no exercise (0.17); "Less than 3 hours" and "More than 9 hours" scored a
    neutral 0.5.
  - The mental-health match was a substring test, and "male" is inside "female", so men got
    women's figures (Female comes first in the lookup).
- Conditions missing from the mental-health lookup add no burden, so "Yes" with only unlisted
  conditions scores 1.0.
