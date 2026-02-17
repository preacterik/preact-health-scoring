"""
Health Scorer - v0.2.0 (Redesigned Factors)

This module provides the updated health scoring function that uses redesigned
factors (H, R, C ∈ [0, 1]) for the quadratic health model.

Key changes:
- Uses risk_factor_redesigned.py (R ∈ [0, 1])
- Uses health_factor_redesigned.py (H ∈ [0, 1])
- Uses comorbidity_factor_redesigned.py (C ∈ [0, 1])
- New function: compute_overall_health_score_v2()
- Original function preserved in health_scorer.py for comparison

Model: H(x) = ax² + bx + c
Where:
- a = -α·R  (curvature coefficient, negative for parabola opening downward)
- b = β·H   (linear coefficient, positive for growth)
- c = γ·C   (intercept, represents comorbidity burden)
- α, β, γ are geometry parameters (separate from measurement)
"""

from typing import Any, Dict
from .db import (
    fetch_survey_responses, 
    fetch_age_days, 
    update_survey_scores, 
    fetch_question_mapping, 
    fetch_mental_health_factor_lookup, 
    fetch_question_response_options, 
    fetch_risk_lookup, 
    fetch_social_determinant_weights, 
    fetch_health_conditions, 
    fetch_family_history,
    save_model_output,
    save_latent_factors
)
from .utils import build_survey_data

# Import redesigned factor scorers
from .risk_factor_redesigned import RiskFactorScorer
from .health_factor_redesigned import HealthFactorScorer
from .comorbidity_factor_redesigned import ComorbidityFactorScorer


def compute_overall_health_score_v2(
    survey_key: int, 
    user_key: int,
    alpha: float = 0.001,  # Geometry parameter for risk (controls parabola curvature)
    beta: float = 10.0,    # Geometry parameter for health (controls linear growth)
    gamma: float = 0.0,     # Geometry parameter for comorbidity (controls intercept)
    is_production: bool = True
) -> Dict[str, Any]:
    """
    Compute overall health score using redesigned factors (v0.2.0).
    
    This function uses the redesigned factor scorers that output bounded [0,1] indices:
    - H ∈ [0, 1]: Health factor (wellness assets)
    - R ∈ [0, 1]: Risk factor (risk burden)
    - C ∈ [0, 1]: Comorbidity factor (comorbidity burden)
    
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
        
    Returns:
        Dict with:
        - H: Health factor ∈ [0, 1]
        - R: Risk factor ∈ [0, 1]
        - C: Comorbidity factor ∈ [0, 1]
        - a, b, c: Model coefficients
        - health_score: Final health score at current age
        - peak_age: Age at which health score is maximized
        - max_health: Maximum health score (at peak age)
        - _output_id: Model output ID for tracking
    """
    # Fetch survey data
    responses = fetch_survey_responses(survey_key, user_key)
    age_days = fetch_age_days(survey_key, user_key)
    survey_data = build_survey_data(responses, age_days)

    # Fetch lookup tables
    question_map = fetch_question_mapping()
    question_options = fetch_question_response_options()
    mental_health_lookup = fetch_mental_health_factor_lookup()
    risk_lookup = fetch_risk_lookup()
    determinant_weights = fetch_social_determinant_weights()
    condition_weights, condition_name_to_key, condition_metadata = fetch_health_conditions()
    family_history = fetch_family_history(survey_key, user_key)

    # Initialize redesigned factor scorers
    
    health_scorer = HealthFactorScorer(question_map, question_options, mental_health_lookup)
    risk_scorer = RiskFactorScorer(question_map, question_options, risk_lookup, condition_metadata)
    comorbidity_scorer = ComorbidityFactorScorer(
        question_map, question_options, condition_weights, 
        condition_name_to_key, condition_metadata, family_history
    )

    # Calculate factors
    C, c_components = comorbidity_scorer.score(survey_data)
    personal_condition_keys = survey_data.get('comorbidity', {}).get('conditions', [])
    family_condition_keys = survey_data.get('family_condition_keys', [])
    
    H, exercise_score, nutrition_score, exercise_data, h_components = health_scorer.score(survey_data)
    R, r_components = risk_scorer.score(survey_data, exercise_score, nutrition_score, exercise_data)
    
    # Validation: Verify all factors are in [0, 1]
    validation_passed = True
    
    if not (0 <= H <= 1):
        import warnings
        warnings.warn(f"Health factor H = {H:.4f} is outside valid range [0, 1]")
        validation_passed = False
    
    if not (0 <= R <= 1):
        import warnings
        warnings.warn(f"Risk factor R = {R:.4f} is outside valid range [0, 1]")
        validation_passed = False
    
    if not (0 <= C <= 1):
        import warnings
        warnings.warn(f"Comorbidity factor C = {C:.4f} is outside valid range [0, 1]")
        validation_passed = False
    
    # Calculate model coefficients
    a = -alpha * R  # Negative for parabola opening downward
    b = beta * H    # Positive for health growth
    c = gamma * C   # Comorbidity burden at intercept
    
    # Calculate peak age (vertex of parabola)
    if abs(a) < 0.0001:
        peak_age = float('inf')
        max_health = float('inf')
    else:
        peak_age = -b / (2 * a)
        max_health = a * peak_age**2 + b * peak_age + c
        
        # Warn if peak age is outside plausible range
        if peak_age < 0 or peak_age > 120:
            import warnings
            warnings.warn(f"Peak age {peak_age:.2f} is outside plausible range [0, 120]")
    
    # Calculate current health score
    age_years = age_days / 365.0
    health_score = a * age_years**2 + b * age_years + c
    
    # Additional diagnostics
    print(f"\n{'='*80}")
    print(f"=== Model Diagnostics ===")
    print(f"{'='*80}")
    
    # Calculate health at birth
    health_at_birth = c
    print(f"Health at birth (age=0): {health_at_birth:.6f}")
    
    if abs(health_at_birth) < 0.001:
        print(f"✓ Health at birth ≈ 0 (within tolerance)")
    else:
        print(f"⚠️  Health at birth = {health_at_birth:.6f} (expected ≈ 0 for most models)")
    
    # Calculate roots (if parabola)
    if abs(a) >= 0.0001:
        discriminant = b**2 - 4*a*c
        print(f"\nDiscriminant (b² - 4ac): {discriminant:.6f}")
        
        if discriminant >= 0:
            import math
            sqrt_disc = math.sqrt(discriminant)
            root1 = (-b - sqrt_disc) / (2*a)
            root2 = (-b + sqrt_disc) / (2*a)
            
            roots_sorted = sorted([root1, root2])
            print(f"Roots (health crosses 0 at):")
            print(f"  Root 1: {roots_sorted[0]:.2f} years")
            print(f"  Root 2: {roots_sorted[1]:.2f} years")
            
            if roots_sorted[0] < 0 < roots_sorted[1]:
                print(f"✓ One negative root, one positive (typical aging pattern)")
            elif roots_sorted[1] < 0:
                print(f"⚠️  Both roots negative (health always negative)")
            elif roots_sorted[0] > 0:
                print(f"✓ Both roots positive (health positive in youth, negative in old age)")
        else:
            print(f"⚠️  Discriminant negative - parabola never crosses 0")
    
    # Persist results to database
    update_survey_scores(
        survey_key=survey_key,
        user_key=user_key,
        health_factor=b,  # Store coefficient b (= β·H)
        risk_factor=a,    # Store coefficient a (= -α·R)
        comorbid_factor=c,  # Store coefficient c (= γ·C)
        health_score=health_score,
    )
    
    # Save model output to consumermodel schema for tracking
    
    validation_errors = []
    is_valid = True
    
    # Check validation criteria for v0.2.0
    if not (0 <= H <= 1):
        validation_errors.append(f"H = {H:.4f} outside [0, 1]")
        is_valid = False
    
    if not (0 <= R <= 1):
        validation_errors.append(f"R = {R:.4f} outside [0, 1]")
        is_valid = False
    
    if not (0 <= C <= 1):
        validation_errors.append(f"C = {C:.4f} outside [0, 1]")
        is_valid = False
    
    if peak_age != float('inf'):
        if not (0 <= peak_age <= 120):
            validation_errors.append(f"Peak age {peak_age:.2f} outside plausible range [0, 120]")
            is_valid = False
    
    if health_score < 0:
        validation_errors.append(f"Negative health score: {health_score:.2f}")
        is_valid = False
    
    # Calculate discriminant and roots for saving
    if abs(a) >= 0.0001:
        discriminant = b**2 - 4*a*c
        if discriminant >= 0:
            import math
            sqrt_disc = math.sqrt(discriminant)
            root1 = (-b - sqrt_disc) / (2*a)
            root2 = (-b + sqrt_disc) / (2*a)
        else:
            root1, root2 = None, None
            validation_errors.append(f"Negative discriminant: {discriminant:.6f}")
            is_valid = False
    else:
        discriminant = 0
        root1, root2 = None, None
    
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
        vertex_age=peak_age if peak_age != float('inf') else None,
        vertex_height=max_health if max_health != float('inf') else None,
        discriminant=discriminant,
        root_1=root1,
        root_2=root2,
        health_score=health_score,
        is_valid=is_valid,
        validation_errors=validation_errors if validation_errors else None,
        notes=f"v0.2.0 normalized factors. Geometry params: α={alpha}, β={beta}, γ={gamma}",
        is_production=is_production
    )
    
    # Save latent factors for consumer insights
    save_latent_factors(
        survey_key=survey_key,
        user_key=user_key,
        output_id=output_id,
        version_name='v0.2.0',
        age_days=age_days,
        age_years=age_years,
        h_components=h_components,
        r_components=r_components,
        c_components=c_components,
        personal_condition_keys=personal_condition_keys,
        family_condition_keys=family_condition_keys,
        notes=f"Geometry params: α={alpha}, β={beta}, γ={gamma}"
    )
    
    # Return comprehensive results
    result = {
        # Raw factors (bounded [0,1])
        "H": H,
        "R": R,
        "C": C,
        
        # Model coefficients
        "a": a,  # -α·R
        "b": b,  # β·H
        "c": c,  # γ·C
        
        # Geometry parameters (for reference)
        "alpha": alpha,
        "beta": beta,
        "gamma": gamma,
        
        # Health scores
        "health_score": health_score,
        "peak_age": peak_age,
        "max_health": max_health,
        
        # Legacy compatibility
        "health_factor": b,
        "risk_factor": a,
        "comorbid_factor": c,
        
        # Component breakdowns for analysis
        "h_components": h_components,
        "r_components": r_components,
        "c_components": c_components,
        
        # Additional context
        "age_years": age_years,
        "age_days": age_days,
        "validation_passed": is_valid,
        "validation_errors": validation_errors if validation_errors else None,
        
        # Model diagnostics
        "discriminant": discriminant,
        "root_1": root1,
        "root_2": root2,
        "health_at_birth": c,
        
        # Model tracking
        "_output_id": output_id
    }
    
    return result
