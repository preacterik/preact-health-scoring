from typing import Any, Dict
from ..db import (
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
    save_model_output
)
from ..utils import build_survey_data
from .health_factor import HealthFactorScorer
from .risk_factor import RiskFactorScorer
from .comorbidity_factor import ComorbidityFactorScorer

import logging

logger = logging.getLogger(__name__)


def compute_overall_health_score(survey_key: int, user_key: int, is_production: bool = True) -> Dict[str, Any]:
    """Compute and persist the overall health score for a survey/user.

    This function fixes previous non-Python operators and provides safe
    fallbacks for missing weights (country/physical environment). The
    formula is intentionally unchanged aside from syntax corrections.
    
    Args:
        survey_key: Survey identifier
        user_key: User identifier
        is_production: If True, marks output as production (updates fact_survey via triggers)
    """
    logger.debug(f"\n=== DEBUG: compute_overall_health_score ===")
    logger.debug(f"survey_key={survey_key}, user_key={user_key}")
    
    responses = fetch_survey_responses(survey_key, user_key)
    logger.debug(f"\nFetched {len(responses)} responses")
    if responses:
        logger.debug(f"Sample response keys: {list(responses[0].keys()) if responses else 'None'}")
    
    age_days = fetch_age_days(survey_key, user_key)
    logger.debug(f"Age in days: {age_days}")
    
    survey_data = build_survey_data(responses, age_days)
    logger.debug(f"\nSurvey data structure:")
    logger.debug(f"  - age_days: {survey_data.get('age_days')}")
    logger.debug(f"  - health responses: {len(survey_data.get('health', {}))} items")
    logger.debug(f"  - risk responses: {len(survey_data.get('risk', {}))} items")
    logger.debug(f"  - comorbidity responses: {len(survey_data.get('comorbidity', {}))} items")
    logger.debug(f"  - sex_country: {survey_data.get('sex_country')}")

    # Get question mapping once
    question_map = fetch_question_mapping()
    question_options = fetch_question_response_options()
    mental_health_lookup = fetch_mental_health_factor_lookup()
    risk_lookup = fetch_risk_lookup()
    determinant_weights = fetch_social_determinant_weights()
    condition_weights, condition_name_to_key, condition_metadata = fetch_health_conditions()
    family_history = fetch_family_history(survey_key, user_key)
    
    logger.debug(f"\nFetched lookup data:")
    logger.debug(f"  - question_map: {len(question_map)} entries")
    logger.debug(f"  - question_options: {len(question_options)} entries")
    logger.debug(f"  - mental_health_lookup: {len(mental_health_lookup)} entries")
    logger.debug(f"  - risk_lookup: {len(risk_lookup)} entries")
    logger.debug(f"  - determinant_weights: {determinant_weights}")
    logger.debug(f"  - condition_weights: {len(condition_weights)} entries")
    logger.debug(f"  - condition_name_to_key: {len(condition_name_to_key)} entries")
    logger.debug(f"  - condition_metadata: {len(condition_metadata)} entries")
    logger.debug(f"  - family_history: {len(family_history)} conditions with family history")

    health_scorer = HealthFactorScorer(question_map, question_options, mental_health_lookup)
    risk_scorer = RiskFactorScorer(question_map, question_options, risk_lookup, condition_metadata)
    comorbidity_scorer = ComorbidityFactorScorer(question_map, question_options, condition_weights, condition_name_to_key, condition_metadata, family_history)

    logger.debug(f"\n=== Calculating Scores ===")
    
    # Step 1: Calculate comorbidity FIRST to get condition data
    logger.debug(f"\n--- Step 1: Comorbidity Factor ---")
    comorbid_factor_raw = comorbidity_scorer.score(survey_data)
    logger.debug(f"Comorbid Factor (raw): {comorbid_factor_raw}")
    
    # Get condition keys that were parsed and stored in survey_data
    personal_condition_keys = survey_data.get('personal_condition_keys', [])
    family_condition_keys = survey_data.get('family_condition_keys', [])
    logger.debug(f"Personal conditions: {personal_condition_keys}")
    logger.debug(f"Family conditions: {family_condition_keys}")
    
    # Step 2: Calculate health factor (uses comorbidity data for immune system scoring)
    logger.debug(f"\n--- Step 2: Health Factor ---")
    health_factor_raw, exercise_score, nutrition_score, exercise_data = health_scorer.score(survey_data)
    logger.debug(f"Health Factor (raw): {health_factor_raw}")
    logger.debug(f"  - Exercise score: {exercise_score}")
    logger.debug(f"  - Nutrition score: {nutrition_score}")
    logger.debug(f"  - Exercise data: {exercise_data}")
    
    # Step 3: Calculate risk factor (uses exercise/nutrition from health scoring)
    logger.debug(f"\n--- Step 3: Risk Factor ---")
    risk_factor_raw = risk_scorer.score(survey_data, exercise_score, nutrition_score, exercise_data)
    logger.debug(f"Risk Factor (raw): {risk_factor_raw}")
    
    # Apply social determinant weights
    logger.debug(f"\n=== Applying Social Determinant Weights ===")
    # Database returns keys as 'health', 'risk', 'comorbidity' (without '_factor' suffix)
    health_weight = determinant_weights.get("health", determinant_weights.get("health_factor", 1.0))
    risk_weight = determinant_weights.get("risk", determinant_weights.get("risk_factor", 1.0))
    comorbid_weight = determinant_weights.get("comorbidity", determinant_weights.get("comorbidity_factor", 1.0))
    
    # Show whether weights are from database or defaults
    if not determinant_weights:
        logger.warning(f"⚠️  WARNING: No social determinant weights found in database - using defaults (all 1.0)")
    else:
        logger.debug(f"✓ Loaded {len(determinant_weights)} social determinant weights from database")
    
    logger.debug(f"\nWeights being applied:")
    logger.debug(f"  - health_weight: {health_weight} {'(default)' if 'health' not in determinant_weights and 'health_factor' not in determinant_weights else '(from DB)'}")
    logger.debug(f"  - risk_weight: {risk_weight} {'(default)' if 'risk' not in determinant_weights and 'risk_factor' not in determinant_weights else '(from DB)'}")
    logger.debug(f"  - comorbid_weight: {comorbid_weight} {'(default)' if 'comorbidity' not in determinant_weights and 'comorbidity_factor' not in determinant_weights else '(from DB)'}")
    
    health_factor = health_factor_raw * health_weight
    risk_factor = risk_factor_raw * risk_weight
    comorbid_factor = comorbid_factor_raw * comorbid_weight
    
    logger.debug(f"\nWeighted factors calculation:")
    logger.debug(f"  Health Factor:    {health_factor_raw:.6f} × {health_weight:.6f} = {health_factor:.6f}")
    logger.debug(f"  Risk Factor:      {risk_factor_raw:.6f} × {risk_weight:.6f} = {risk_factor:.6f}")
    logger.debug(f"  Comorbid Factor:  {comorbid_factor_raw:.6f} × {comorbid_weight:.6f} = {comorbid_factor:.6f}")

    # Validation checks
    logger.debug(f"\n=== Validation Checks ===")
    
    # Check 1: risk_factor should be negative (parabola opens downward)
    # Special case: if risk_factor is 0, we have a linear model instead of parabola
    if abs(risk_factor) < 0.0001:  # Essentially zero
        logger.warning(f"⚠️  SPECIAL CASE: risk_factor ≈ 0 ({risk_factor:.6f})")
        logger.debug(f"   This creates a LINEAR model instead of parabolic (very healthy individual!)")
        logger.debug(f"   Health score = health_factor × age + comorbid_factor")
        
        # For linear model, we'll set a small negative risk_factor to maintain parabola shape
        # This prevents division by zero while still giving reasonable results
        risk_factor = -0.0001
        logger.debug(f"   Using minimal risk_factor: {risk_factor:.6f} to maintain model validity")
    elif risk_factor >= 0:
        logger.warning(f"⚠️  WARNING: risk_factor is {risk_factor:.6f} (should be negative)")
        logger.debug(f"   Converting to negative: {risk_factor:.6f} → {-abs(risk_factor):.6f}")
        risk_factor = -abs(risk_factor)
    else:
        logger.debug(f"✓ risk_factor is negative: {risk_factor:.6f}")
    
    # Check 2: Verify parabola crosses through 0 at birth and at end of life
    logger.debug(f"\nParabola root validation:")
    logger.debug(f"  (Health score should be 0 at birth and cross 0 again later in life)")
    
    # Calculate health score at age = 0
    score_at_birth = (risk_factor * (0) ** 2) + (health_factor * 0) + comorbid_factor
    logger.debug(f"\nScore at birth (age = 0):")
    logger.debug(f"  = {risk_factor:.6f} × 0² + {health_factor:.6f} × 0 + {comorbid_factor:.6f}")
    logger.debug(f"  = {score_at_birth:.6f}")
    
    if abs(score_at_birth) < 0.001:  # Allow small floating point error
        logger.debug(f"✓ Score at birth ≈ 0 (within tolerance)")
    else:
        logger.error(f"❌ ERROR: Score at birth is {score_at_birth:.6f}, not 0!")
        logger.debug(f"   For model validity, comorbid_factor should equal 0 when other factors properly calibrated")
    
    # Calculate the two roots using quadratic formula: age = (-b ± √(b² - 4ac)) / 2a
    # Where: risk_factor × age² + health_factor × age + comorbid_factor = 0
    # Note: risk_factor is now guaranteed to be non-zero from validation above
    discriminant = (health_factor ** 2) - (4 * risk_factor * comorbid_factor)
    logger.debug(f"\nDiscriminant (b² - 4ac):")
    logger.debug(f"  = {health_factor:.6f}² - 4 × {risk_factor:.6f} × {comorbid_factor:.6f}")
    logger.debug(f"  = {discriminant:.6f}")
    
    if discriminant >= 0:
        import math
        sqrt_discriminant = math.sqrt(discriminant)
        # Safe to divide by risk_factor now (validated to be non-zero above)
        root1 = (-health_factor - sqrt_discriminant) / (2 * risk_factor)
        root2 = (-health_factor + sqrt_discriminant) / (2 * risk_factor)
        
        logger.debug(f"\nParabola crosses 0 at ages:")
        logger.debug(f"  Root 1: {root1:.2f} years")
        logger.debug(f"  Root 2: {root2:.2f} years")
        
        # Check if one root is near 0 and the other is positive
        roots_sorted = sorted([root1, root2])
        if abs(roots_sorted[0]) < 0.1 and roots_sorted[1] > 0:
            logger.debug(f"✓ Valid: Parabola crosses 0 at birth (~{roots_sorted[0]:.2f}) and later in life ({roots_sorted[1]:.2f} years)")
        else:
            logger.warning(f"⚠️  WARNING: Roots are {roots_sorted[0]:.2f} and {roots_sorted[1]:.2f}")
            logger.debug(f"   Expected: one root ≈ 0 (birth) and one positive (later in life)")
    else:
        logger.error(f"❌ ERROR: Discriminant is negative ({discriminant:.6f})")
        logger.debug(f"   Parabola never crosses 0 - model is invalid!")

    # safe math for vertex form parameters
    logger.debug(f"\n=== Calculating Final Score ===")
    logger.debug(f"Inputs to vertex calculation:")
    logger.debug(f"  - health_factor (weighted): {health_factor:.6f}")
    logger.debug(f"  - risk_factor (weighted): {risk_factor:.6f}")
    logger.debug(f"  - comorbid_factor (weighted): {comorbid_factor:.6f}")
    
    try:
        # All divisions by risk_factor are now safe (validated to be non-zero above)
        k = comorbid_factor - (health_factor ** 2) / (4 * risk_factor)
        h = - (health_factor / (2 * risk_factor))
        logger.debug(f"\nVertex form parameters:")
        logger.debug(f"  h = -(health_factor / (2 × risk_factor))")
        logger.debug(f"  h = -({health_factor:.6f} / (2 × {risk_factor:.6f})) = {h:.6f}")
        logger.debug(f"  k = comorbid_factor - (health_factor² / (4 × risk_factor))")
        logger.debug(f"  k = {comorbid_factor:.6f} - ({health_factor:.6f}² / (4 × {risk_factor:.6f})) = {k:.6f}")
    except ZeroDivisionError as e:
        # This should not happen due to validation above, but keep as safety net
        logger.error(f"❌ CRITICAL ERROR: Division by zero in vertex calculation: {e}")
        logger.debug(f"   Risk factor was: {risk_factor:.6f}")
        logger.debug(f"   This indicates a bug in the validation logic - please report!")
        k = float(comorbid_factor or 0)
        h = 0.0
        logger.debug(f"Using fallback: h={h:.6f}, k={k:.6f}")
    except Exception as e:
        # Catch any other unexpected errors
        logger.warning(f"⚠️  Unexpected exception in vertex calculation: {e}")
        k = float(comorbid_factor or 0)
        h = 0.0
        logger.debug(f"Using fallback: h={h:.6f}, k={k:.6f}")

    # calculate the user's age in years to compute the health score
    age_years = age_days / 365
    logger.debug(f"\nAge calculation:")
    logger.debug(f"  Age in years: {age_days} days / 365 = {age_years:.2f} years")

    # Placeholder multipliers until country/environment weights are added
    country_factor = 1.0
    physical_env = 1.0

    health_score = ((risk_factor * (age_years - h) ** 2) + k) * (country_factor * physical_env)
    logger.debug(f"\nFinal Health Score Calculation:")
    logger.debug(f"  Formula: ((risk_factor × (age_years - h)²) + k) × (country_factor × physical_env)")
    logger.debug(f"  = (({risk_factor:.6f} × ({age_years:.2f} - {h:.6f})²) + {k:.6f}) × ({country_factor} × {physical_env})")
    logger.debug(f"  = (({risk_factor:.6f} × {(age_years - h):.6f}²) + {k:.6f}) × {country_factor * physical_env}")
    logger.debug(f"  = (({risk_factor:.6f} × {(age_years - h)**2:.6f}) + {k:.6f}) × {country_factor * physical_env}")
    logger.debug(f"  = ({risk_factor * (age_years - h)**2:.6f} + {k:.6f}) × {country_factor * physical_env}")
    logger.debug(f"  = {(risk_factor * (age_years - h)**2 + k):.6f} × {country_factor * physical_env}")
    logger.debug(f"  = {health_score:.6f}")
    logger.debug(f"\n✓ Final Health Score: {health_score:.6f}")

    # Save scores to fact_survey (production runs only; test runs are kept
    # in consumermodel.model_outputs for comparison)
    if is_production:
        update_survey_scores(
            survey_key=survey_key,
            user_key=user_key,
            health_factor=health_factor,
            risk_factor=risk_factor,
            comorbid_factor=comorbid_factor,
            health_score=health_score,
        )
    
    # Save model output to consumermodel schema for tracking (v0.1.0)
    validation_errors = []
    is_valid = True
    
    # Check validation criteria
    if not (0 <= h <= 120):
        validation_errors.append(f"Peak age {h:.2f} outside plausible range [0, 120]")
        is_valid = False
    
    if health_score < 0:
        validation_errors.append(f"Negative health score: {health_score:.2f}")
        is_valid = False
    
    if discriminant < 0:
        validation_errors.append(f"Negative discriminant: {discriminant:.6f}")
        is_valid = False
    
    output_id = save_model_output(
        version_name='v0.1.0',
        survey_key=survey_key,
        age_years=age_years,
        health_factor=health_factor,
        risk_factor=risk_factor,
        comorbidity_factor=comorbid_factor,
        a_coefficient=risk_factor,
        b_coefficient=health_factor,
        c_coefficient=comorbid_factor,
        vertex_age=h,
        vertex_height=k,
        discriminant=discriminant,
        root_1=root1 if discriminant >= 0 else None,
        root_2=root2 if discriminant >= 0 else None,
        health_score=health_score,
        is_valid=is_valid,
        validation_errors=validation_errors if validation_errors else None,
        notes=f"v0.1.0 raw factors (no normalization). country_factor={country_factor}, physical_env={physical_env}",
        is_production=is_production
    )

    return {
        "health_factor": health_factor,
        "risk_factor": risk_factor,
        "comorbid_factor": comorbid_factor,
        "health_score": health_score,
        "_output_id": output_id,
    }