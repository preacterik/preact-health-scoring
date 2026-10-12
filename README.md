# Preact Health scoring

The open-source scoring algorithm behind [Preact Health Core](https://preacthealth.com): a personal
health score from a survey, like a credit score for your health. MIT licence.

This repository mirrors the `preact/` package and its scoring documentation from Preact Health's
main codebase.

## What it does

The Python library behind Preact Core's health scores. It models a person's health over age as a
parabola built from three normalized factors: wellness assets (H), risk burdens (R) and
comorbidity (C), each in [0, 1].

## Models

**v0.2.0 (current).** `health(age) = a·age² + b·age + c`, with

```
a = -α·R    risk bends the curve down
b =  β·H    wellness drives growth
c =  γ·C    comorbidity sets the intercept
```

The result also reports the peak age. Production parameters are α = 0.1000, β = 5.7717,
γ = 2.7816 (the API's `PROD_ALPHA`, `PROD_BETA` and `PROD_GAMMA`; the reasoning is in
[docs/V0_2_0_PRODUCTION_PARAMETERS.md](docs/V0_2_0_PRODUCTION_PARAMETERS.md)). The library
functions' own defaults are older (α 0.001, β 10.0, γ 0.0), so pass the production values
explicitly.

**v0.1.0 (legacy).** An additive factor model. It only rescores surveys stored in the database.

## Use

```bash
pip install -e preact
```

Without a database, as the API's `/score/v020` does:

```python
from preact.health_scorer.v020.health_scorer_core import compute_health_score_from_data

result = compute_health_score_from_data(
    survey_data=survey_data,        # answers keyed by question id
    lookup_tables=lookup_tables,    # question_map, risk_lookup, condition_weights, ...
    alpha=0.1, beta=5.7717, gamma=2.7816,
)
result["health_score"], result["H"], result["R"], result["C"], result["peak_age"]
```

With the database (reads the survey and reference tables, and can write the scores back):

```python
from preact.health_scorer import compute_health_score   # the version router

compute_health_score(survey_key=..., user_key=..., version="v0.2.0",
                     is_production=False, alpha=0.1, beta=5.7717, gamma=2.7816)
```

`is_production=False` saves a test output and leaves the survey's production score alone.

## Layout

| Path | What |
|---|---|
| `preact/health_scorer/health_scorer_router.py` | Picks the model version (or the active one from the database) |
| `preact/health_scorer/v020/` | `health_factor.py`, `risk_factor.py`, `comorbidity_factor.py`; `health_scorer_core.py` (pure computation); `health_scorer.py` (database wrapper) |
| `preact/health_scorer/v010/` | The legacy model |
| `preact/health_scorer/db.py`, `utils.py` | Database access and the shared reference-table loader |
| `preact/tests/` | Unit, integration and regression tests ([preact/tests/README.md](preact/tests/README.md)) |

## Tests

```bash
pytest preact/tests/test_health_scorer_unit.py      # no database needed
```

The integration and regression tests need a database; see [preact/tests/README.md](preact/tests/README.md).

## Method

Each factor's method is documented in `docs/`:
[health](docs/HEALTH_SCORING_DOCUMENTATION.md),
[risk](docs/RISK_SCORING_DOCUMENTATION.md),
and [comorbidity](docs/COMORBIDITY_SCORING_DOCUMENTATION.md).
