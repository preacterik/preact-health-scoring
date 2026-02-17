"""
Health Scorer v0.2.0 - Redesigned Normalized Factors

Quadratic model with bounded [0,1] normalized factors.

Key improvements:
- Health factor H ∈ [0, 1]: Normalized wellness asset index
- Risk factor R ∈ [0, 1]: Normalized risk burden index
- Comorbidity factor C ∈ [0, 1]: Normalized Charlson Index
- Geometry separation: α, β, γ parameters control model shape
- Model: Health(age) = -α·R·age² + β·H·age + γ·C

Main function:
- compute_overall_health_score_v2(survey_key, user_key, alpha, beta, gamma, is_production)

Factor scorers:
- HealthFactorScorer: Computes H from 8 weighted components
- RiskFactorScorer: Computes R from behavioral, clinical, and condition risks
- ComorbidityFactorScorer: Computes C from Charlson Index with family history
"""

from .health_scorer import compute_overall_health_score
from .health_factor import HealthFactorScorer
from .risk_factor import RiskFactorScorer
from .comorbidity_factor import ComorbidityFactorScorer

__all__ = [
    'compute_overall_health_score',
    'HealthFactorScorer',
    'RiskFactorScorer',
    'ComorbidityFactorScorer'
]
