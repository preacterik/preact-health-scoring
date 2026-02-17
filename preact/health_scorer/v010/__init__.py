"""
Health Scorer v0.1.0 - Original Implementation

Original quadratic model with raw (unnormalized) factors.

Key characteristics:
- Health factor H: raw sum (no upper bound)
- Risk factor R: negative value (pre-formatted for curvature)
- Comorbidity factor C: Charlson × baseline transformation
- Model: Health(age) = a·age² + b·age + c
  where a = R (already negative), b = H (raw sum), c = C (Charlson-based)

Main function:
- compute_overall_health_score(survey_key, user_key)
"""

from .health_scorer import compute_overall_health_score

__all__ = ['compute_overall_health_score']
