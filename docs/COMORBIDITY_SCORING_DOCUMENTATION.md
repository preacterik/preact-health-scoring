# Comorbidity factor (C), v0.2.0

C measures chronic-disease burden on a 0–1 scale: 0 is no reported conditions, 1 is a Charlson
total of 10 or more. Checked line by line against
`preact/health_scorer/v020/comorbidity_factor.py` on 2026-10-12.

```latex
C = \min\left(1,\; \frac{\text{raw Charlson}}{10}\right)
```

In the model, C sets the intercept `c = γ·C`.

## Raw Charlson

**The person's own conditions** (`comorbidity` question): the sum of each condition's Charlson
Comorbidity Index weight (`common.dim_health_conditions.charlson_weight`, 0–6). Conditions with
weight 0, mental-health conditions among them, add nothing here (mental health is in H's a8).
Condition key 1 means "None" and is skipped.

**Family history** (`familyhx` question): each condition counts once, however many relatives
have it. Only conditions with `has_genetic_component` count, and conditions the person reports
themselves are skipped. Each adds:

```latex
\max(\text{Charlson weight}, 1) \times \text{family\_risk\_weight} \times 0.1
```

`family_risk_weight` comes from the condition table (0.1 when not set), so a typical family
condition adds 1% of a personal condition's weight, not 10%.

**Age 0:** C is 0, but family history is still parsed for the risk factor.

## Matching answers to conditions

Answers are condition keys (`[31]`, `31`) or names. Names match exactly, then by normalized
tokens (at least 60% overlap), then through a short list of typo and synonym mappings kept for
old free-text test data (for example "hay fever" and "allergic rhinitis" map to Asthma, and
"heart disease" to Myocardial Infarct). The app sends keys, so the fuzzy rules only matter for
legacy text.

## Side effects

`score()` writes the parsed keys back into `survey_data`: `comorbidity.conditions` and
`family_condition_keys`. The risk factor reads both, so C must be scored before R.

## Known issues (2026-10-12 review)

1. **In production, comorbidity raises the score.** The production γ is +2.7816, and C is a
   burden (higher is sicker), so `c = γ·C` adds up to 2.8 points for the sickest people. The
   calibration searched γ in [−100, 10] and calls it a "comorbidity penalty"
   (`VERSION_HISTORY.md`, `api/main.py`); the optimizer landed on a positive value. At a typical
   C of 0.3 the effect is about +0.8 points.
2. Older docs and the class docstring say family history is weighted at 10%; the code weights it
   at about 1% (see above).
3. The fuzzy synonym list maps conditions that aren't the same (hay fever → asthma, any "heart
   disease" → heart attack). Harmless while the app sends keys.
