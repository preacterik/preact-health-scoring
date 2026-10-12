# Risk factor (R), v0.2.0

R measures a person's risk burden on a 0–1 scale: 0 is no risk, 1 is the cap. It sums weighted
behavioral risks, clinical-indicator risks and condition risks, then divides by 3 and caps at 1.
Checked line by line against `preact/health_scorer/v020/risk_factor.py` on 2026-10-12.

```latex
R = \min\left(1,\; \frac{\sum_j v_j \, r_j \;+\; \sum_k v_k \, r_k \;+\; R_{\text{conditions}}}{3}\right)
```

In the model, R sets the curvature `a = -α·R`: more risk, an earlier peak and a faster decline.

## Weights (v)

Each risk's weight v is the `risk_factor` value in the risk lookup (`risk_lookup`, from the
database) for the risk's abbreviation and the person's age band. If none matches, v = 0.5. A
behavioral risk of 0 gets no weight.

## Behavioral risks (r, each 0–1)

| Risk | Abbrev. | How r is computed |
|---|---|---|
| Smoking | SMK | days a week × packs a day ÷ 21 (7 days × 3 packs), capped at 1. "More than 5 …" answers count as 6 (all three substances). |
| Alcohol | ALC | drinks a week ÷ heavy-drinking threshold (NIAAA: 8 for women, 15 for men, 8 otherwise), capped at 1 |
| Drugs | DRG | uses a week × 1 ÷ 35, capped at 1 (there is no amount question, so amount counts as 1) |
| BMI | BMI | U-curve below |
| Physical inactivity | PHI | 1 − a3 (the health factor's physical activity) |
| Diet | DTR | 1 − a5 (the health factor's nutrition) |

**Not currently** (smoking, alcohol, drugs): the current-use value divided by the months since
the last use (`*lastdate`, `YYYY-MM-DD`). Under one month, or with no date, it is 0.

**BMI** from weight and height (lbs and inches converted to kg and m):

| BMI | r |
|---|---|
| below 18.5 | (18.5 − BMI) ÷ 6, capped at 1 |
| 18.5 to < 25 | 0 |
| 25 to < 30 | 0.2 to 0.4 (linear); 0 if 25–27 and exercising 4+ days a week, 1+ hour a session |
| 30 to < 35 | 0.5 to 0.7 |
| 35 to < 40 | 0.7 to 0.9 |
| 40 and over | 1.0 |

Missing weight, height or a unit gives 0.

## Clinical-indicator risks

High blood pressure (HBP), high cholesterol (HTC) and high glucose (HPG): 1.0 if the person has
the indicator, 0.5 if from family history, the higher one kept, each times its weight v. A family
history of stroke or TIA counts as family-history HBP (0.5) unless hypertension (condition 32) is
listed itself.

## Condition risks

For each condition the person reports (multiplier 1.0) and each from family history (0.5), the
condition's `risk_factor_mappings` give lookup rows. The first row whose age band fits is used:

```latex
\text{contribution} = \min\left(1,\; \frac{\text{risk\_factor} \times \text{age\_factor} \times m}{1.5}\right)
```

Contributions add up, without a cap before the overall ÷ 3.

## Outputs

`RiskFactorScorer.score()` returns R and each component with its weight, for
`consumermodel.latent_factors`.

## Notes and history

- **Clinical-indicator inputs are unused.** Nothing fills `survey_data["indicators"]` or
  `survey_data["familyhx"]`, so HBP, HTC and HPG come only from the stroke/TIA family rule.
  Reported hypertension, high cholesterol and diabetes still count, through condition risks
  (their `risk_factor_mappings` point at the same HBP, HTC and HPG lookup rows). Filling the
  indicator flags as well would count them twice.
- `_modulate_risk_by_family_history` (raise a risk 50% for a matching family history) is never
  called, and it reads a `condition_category` key that the metadata names `category`.
- Quitting less than a month ago counts as no risk.
- **Fixed 2026-10-12 (branch `scoring/fixes-2026-10`):**
  - `smokeamount`, `alcoholamount` and `drugfrequency` are `integer` questions, and their top
    answers ("More than 5 …") used to be dropped before scoring, so the heaviest users had no
    risk for that substance.
  - High cholesterol and glucose were tracked as `HCL` and `HGL` instead of `HTC` and `HPG`, so
    they never reached `latent_factors`.
