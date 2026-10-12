"""
Health Scorer - v0.2.0 (Database Wrapper)

This module provides database-integrated health scoring functions.
It wraps the core computational functions with database I/O operations.

For open-source/database-free usage, use health_scorer_core.py instead.

Key improvements:
- Risk factor R ∈ [0, 1] (normalized risk burden)
- Health factor H ∈ [0, 1] (normalized wellness assets)
- Comorbidity factor C ∈ [0, 1] (normalized Charlson Index)
- Geometry separation: α, β, γ parameters control model shape independently
- Function: compute_overall_health_score() (with DB I/O)
- Legacy v0.1.0 preserved in ../v0.1.0/ folder

Model: H(age) = -α·R·age² + β·H·age + γ·C
Where:
- a = -α·R  (curvature coefficient, negative for parabola opening downward)
- b = β·H   (linear coefficient, positive for growth)
- c = γ·C   (intercept, represents comorbidity burden)
- α, β, γ are geometry parameters (separate from measurement)
"""

from typing import Any, Dict
import logging
from ..db import (
    fetch_survey_responses,
    fetch_age_days,
    update_survey_scores,
    fetch_family_history,
    fetch_lookup_tables,
    save_model_output,
    save_latent_factors
)
from ..utils import build_survey_data
from .health_scorer_core import compute_health_score_from_data


def compute_overall_health_score(
    survey_key: int, 
    user_key: int,
    alpha: float = 0.001,  # Geometry parameter for risk (controls parabola curvature)
    beta: float = 10.0,    # Geometry parameter for health (controls linear growth)
    gamma: float = 0.0,     # Geometry parameter for comorbidity (controls intercept)
    is_production: bool = True,
    write_to_db: bool = True
) -> Dict[str, Any]:
    """
    Compute overall health score using database integration (v0.2.0).
    
    This function:
    1. Fetches survey data and lookup tables from database
    2. Calls compute_health_score_from_data() for computation
    3. Optionally writes results back to database
    
    For database-free usage, call compute_health_score_from_data() directly.
    
    Model: Health(age) = a·age² + b·age + c
    Where:
    - a = -α·R (negative for parabola opening downward)
    - b = β·H  (positive for growth trajectory)
    - c = γ·C  (comorbidity burden at intercept)
    
    Args:
        survey_key: Survey identifier
        user_key: User identifier
        alpha: Geometry parameter for risk curvature (default: 0.001)
        beta: Geometry parameter for health trajectory (default: 10.0)
        gamma: Geometry parameter for comorbidity intercept (default: 0.0)
        is_production: If True, marks output as production (updates fact_survey via triggers)
        write_to_db: If True, writes results to database (default: True)
        
    Returns:
        Dict with:
        - H: Health factor ∈ [0, 1]
        - R: Risk factor ∈ [0, 1]
        - C: Comorbidity factor ∈ [0, 1]
        - a, b, c: Model coefficients
        - health_score: Final health score at current age
        - peak_age: Age at which health score is maximized
        - max_health: Maximum health score (at peak age)
        - _output_id: Model output ID for tracking (if write_to_db=True)
    """
    logger = logging.getLogger(__name__)
    
    try:
        # Step 1: Fetch survey data from database
        responses = fetch_survey_responses(survey_key, user_key)
        age_days = fetch_age_days(survey_key, user_key)
        survey_data = build_survey_data(responses, age_days)

        # Step 2: Fetch lookup tables from database
        lookup_tables = fetch_lookup_tables(fetch_family_history(survey_key, user_key))
        
        # Step 3: Call core computational function
        result = compute_health_score_from_data(
            survey_data=survey_data,
            lookup_tables=lookup_tables,
            alpha=alpha,
            beta=beta,
            gamma=gamma
        )
        
        # Log detailed scoring breakdown for debugging
        logger.debug("=" * 80)
        logger.debug(f"HEALTH SCORE COMPUTATION - Survey: {survey_key}, User: {user_key}")
        logger.debug("=" * 80)
        logger.debug(f"Parameters: α={alpha:.4f}, β={beta:.4f}, γ={gamma:.4f}")
        logger.debug(f"Age: {result['age_years']:.2f} years")
        logger.debug(f"\nNormalized Factors (0-1 scale):")
        logger.debug(f"  H (Health):      {result['H']:.4f}")
        logger.debug(f"  R (Risk):        {result['R']:.4f}")
        logger.debug(f"  C (Comorbidity): {result['C']:.4f}")
        logger.debug(f"\nModel Coefficients:")
        logger.debug(f"  a = -α·R = {result['a']:.6f}")
        logger.debug(f"  b =  β·H = {result['b']:.6f}")
        logger.debug(f"  c =  γ·C = {result['c']:.6f}")
        logger.debug(f"\nHealth Score: {result['health_score']:.2f}")
        logger.debug(f"Peak Age: {result['peak_age']:.2f} years" if result['peak_age'] else "Peak Age: N/A")
        
        # Log component breakdowns
        for title, key in (
            ("HEALTH COMPONENTS (higher = better)", 'h_components'),
            ("RISK COMPONENTS (higher = worse)", 'r_components'),
            ("COMORBIDITY COMPONENTS", 'c_components'),
        ):
            logger.debug(f"\n--- {title} ---")
            for name, value in result[key].items():
                if isinstance(value, (int, float)):
                    logger.debug(f"  {name}: {value:.4f}")
                else:
                    logger.debug(f"  {name}: {value}")
        logger.debug("=" * 80)
        
        H, R, C = result['H'], result['R'], result['C']
        a, b, c = result['a'], result['b'], result['c']
        health_score = result['health_score']
        age_years = result['age_years']
        
        # Step 4: Optionally write results to database
        output_id = None
        
        if write_to_db:
            # Only production runs touch fact_survey; test runs (is_production=False)
            # are kept in consumermodel.model_outputs for comparison
            if is_production:
                try:
                    update_survey_scores(
                        survey_key=survey_key,
                        user_key=user_key,
                        health_factor=b,  # Store coefficient b (= β·H)
                        risk_factor=a,    # Store coefficient a (= -α·R)
                        comorbid_factor=c,  # Store coefficient c (= γ·C)
                        health_score=health_score,
                    )
                except Exception as e:
                    logger.error(f"Error updating survey scores for survey_key={survey_key}, user_key={user_key}: {str(e)}")
                    # Don't raise - allow model output to be saved even if survey update fails
            
            try:
                # Save model output to consumermodel schema for tracking
                output_id = save_model_output(
                    version_name='v0.2.0',
                    survey_key=survey_key,
                    age_years=age_years,
                    health_factor=H,  # Raw factor
                    risk_factor=R,
                    comorbidity_factor=C,
                    health_factor_normalized=H,  # Already normalized in v0.2.0
                    risk_factor_normalized=R,
                    comorbidity_factor_normalized=C,
                    a_coefficient=a,
                    b_coefficient=b,
                    c_coefficient=c,
                    vertex_age=result['peak_age'],
                    vertex_height=result['max_health'],
                    discriminant=result['discriminant'],
                    root_1=result['root_1'],
                    root_2=result['root_2'],
                    health_score=health_score,
                    is_valid=result['is_valid'],
                    validation_errors=result['validation_errors'],
                    notes=f"v0.2.0 normalized factors. Geometry params: α={alpha}, β={beta}, γ={gamma}",
                    is_production=is_production
                )
            except Exception as e:
                logger.error(f"Error saving model output for survey_key={survey_key}: {str(e)}")
                # Don't raise - continue even if model output save fails
            
            try:
                # Save latent factors for consumer insights
                save_latent_factors(
                    survey_key=survey_key,
                    user_key=user_key,
                    output_id=output_id,
                    version_name='v0.2.0',
                    age_days=age_days,
                    age_years=age_years,
                    h_components=result['h_components'],
                    r_components=result['r_components'],
                    c_components=result['c_components'],
                    personal_condition_keys=result['personal_condition_keys'],
                    family_condition_keys=result['family_condition_keys'],
                    notes=f"Geometry params: α={alpha}, β={beta}, γ={gamma}"
                )
            except Exception as e:
                logger.error(f"Error saving latent factors for survey_key={survey_key}: {str(e)}")
                # Don't raise - continue even if latent factors save fails
        
        # Add output_id to result if available
        if output_id:
            result['_output_id'] = output_id
        
        return result
        
    except Exception as e:
        logger.error(f"Unexpected error in compute_overall_health_score: {str(e)}")
        raise
