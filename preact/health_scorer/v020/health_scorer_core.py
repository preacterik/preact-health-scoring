"""
Health Scorer Core - v0.2.0 (Database-Free)

Pure computational functions for health scoring with no database dependencies.
This module is designed for open-source use and can be called directly with survey data.

Key features:
- Risk factor R ∈ [0, 1] (normalized risk burden)
- Health factor H ∈ [0, 1] (normalized wellness assets)
- Comorbidity factor C ∈ [0, 1] (normalized Charlson Index)
- Geometry separation: α, β, γ parameters control model shape independently

Model: H(age) = -α·R·age² + β·H·age + γ·C
Where:
- a = -α·R  (curvature coefficient, negative for parabola opening downward)
- b = β·H   (linear coefficient, positive for growth)
- c = γ·C   (intercept, represents comorbidity burden)
- α, β, γ are geometry parameters (separate from measurement)
"""

from typing import Any, Dict, Optional
import warnings
import logging
import math

from .risk_factor import RiskFactorScorer
from .health_factor import HealthFactorScorer
from .comorbidity_factor import ComorbidityFactorScorer


def compute_health_score_from_data(
    survey_data: Dict[str, Any],
    lookup_tables: Dict[str, Any],
    alpha: float = 0.001,
    beta: float = 10.0,
    gamma: float = 0.0
) -> Dict[str, Any]:
    """
    Compute health score from survey data without database dependencies.
    
    This is the core open-source function that performs pure computation.
    All required lookup tables must be provided as parameters.
    
    Args:
        survey_data: Structured survey response data with keys:
            - age_days: int
            - health: dict with health-related responses
            - risk: dict with risk-related responses
            - comorbidity: dict with conditions and medications
            - family_condition_keys: list of family history condition keys
            - sex_country: dict with biological sex and country
        lookup_tables: Dict containing all required lookup data:
            - question_map: Question ID to scoring role mapping
            - question_options: Valid response options per question
            - mental_health_lookup: Mental health scoring factors
            - risk_lookup: Risk factor scoring weights
            - determinant_weights: Social determinant weights
            - condition_weights: Condition severity weights
            - condition_name_to_key: Condition name to key mapping
            - condition_metadata: Condition metadata
            - family_history: Family history data (optional)
        alpha: Geometry parameter for risk curvature (default: 0.001)
        beta: Geometry parameter for health trajectory (default: 10.0)
        gamma: Geometry parameter for comorbidity intercept (default: 0.0)
        
    Returns:
        Dict with:
        - H: Health factor ∈ [0, 1]
        - R: Risk factor ∈ [0, 1]
        - C: Comorbidity factor ∈ [0, 1]
        - a, b, c: Model coefficients
        - health_score: Final health score at current age
        - peak_age: Age at which health score is maximized
        - max_health: Maximum health score (at peak age)
        - h_components: Health factor component breakdown
        - r_components: Risk factor component breakdown
        - c_components: Comorbidity factor component breakdown
        - is_valid: Whether all validation checks passed
        - validation_errors: List of validation error messages
        
    Example:
        >>> survey_data = {
        ...     "age_days": 10950,  # 30 years
        ...     "health": {"exercise": 5, "diet": "balanced"},
        ...     "risk": {"smoking": "never", "alcohol": "moderate"},
        ...     "comorbidity": {"conditions": [], "medications": []},
        ...     "family_condition_keys": [],
        ...     "sex_country": {"sex": "female", "country": "USA"}
        ... }
        >>> lookup_tables = load_lookup_tables()  # From database or files
        >>> result = compute_health_score_from_data(survey_data, lookup_tables)
        >>> print(f"Health Score: {result['health_score']:.2f}")
    """
    logger = logging.getLogger(__name__)
    
    try:
        # Extract age
        age_days = survey_data.get('age_days')
        if age_days is None:
            raise ValueError("survey_data must contain 'age_days'")
        age_years = age_days / 365.0
        
        # Extract lookup tables
        question_map = lookup_tables.get('question_map', {})
        question_options = lookup_tables.get('question_options', {})
        mental_health_lookup = lookup_tables.get('mental_health_lookup', {})
        risk_lookup = lookup_tables.get('risk_lookup', {})
        condition_weights = lookup_tables.get('condition_weights', {})
        condition_name_to_key = lookup_tables.get('condition_name_to_key', {})
        condition_metadata = lookup_tables.get('condition_metadata', {})
        family_history = lookup_tables.get('family_history', {})
        
        # Initialize redesigned factor scorers
        health_scorer = HealthFactorScorer(question_map, question_options, mental_health_lookup)
        risk_scorer = RiskFactorScorer(question_map, question_options, risk_lookup, condition_metadata)
        comorbidity_scorer = ComorbidityFactorScorer(
            question_map, question_options, condition_weights,
            condition_name_to_key, condition_metadata, family_history
        )
        
        # Calculate factors
        try:
            C, c_components = comorbidity_scorer.score(survey_data)
            personal_condition_keys = survey_data.get('comorbidity', {}).get('conditions', [])
            family_condition_keys = survey_data.get('family_condition_keys', [])
            
            H, exercise_score, nutrition_score, exercise_data, h_components = health_scorer.score(survey_data)
            R, r_components = risk_scorer.score(survey_data, exercise_score, nutrition_score, exercise_data)
        except Exception as e:
            logger.error(f"Error calculating health factors: {str(e)}")
            raise ValueError(f"Failed to calculate health factors: {str(e)}") from e
        
        # Validation: Verify all factors are in [0, 1]
        validation_errors = []
        is_valid = True
        
        if not (0 <= H <= 1):
            error_msg = f"Health factor H = {H:.4f} is outside valid range [0, 1]"
            warnings.warn(error_msg)
            validation_errors.append(error_msg)
            is_valid = False
        
        if not (0 <= R <= 1):
            error_msg = f"Risk factor R = {R:.4f} is outside valid range [0, 1]"
            warnings.warn(error_msg)
            validation_errors.append(error_msg)
            is_valid = False
        
        if not (0 <= C <= 1):
            error_msg = f"Comorbidity factor C = {C:.4f} is outside valid range [0, 1]"
            warnings.warn(error_msg)
            validation_errors.append(error_msg)
            is_valid = False
        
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
                error_msg = f"Peak age {peak_age:.2f} is outside plausible range [0, 120]"
                warnings.warn(error_msg)
                validation_errors.append(error_msg)
                is_valid = False
        
        # Calculate current health score
        health_score = a * age_years**2 + b * age_years + c
        
        if health_score < 0:
            error_msg = f"Negative health score: {health_score:.2f}"
            validation_errors.append(error_msg)
            is_valid = False
        
        # Calculate discriminant and roots
        discriminant = None
        root1 = None
        root2 = None
        
        if abs(a) >= 0.0001:
            discriminant = b**2 - 4*a*c
            if discriminant >= 0:
                sqrt_disc = math.sqrt(discriminant)
                root1 = (-b - sqrt_disc) / (2*a)
                root2 = (-b + sqrt_disc) / (2*a)
            else:
                error_msg = f"Negative discriminant: {discriminant:.6f}"
                validation_errors.append(error_msg)
                is_valid = False
        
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
            "peak_age": peak_age if peak_age != float('inf') else None,
            "max_health": max_health if max_health != float('inf') else None,
            
            # Parabola properties
            "discriminant": discriminant,
            "root_1": root1,
            "root_2": root2,
            
            # Component breakdowns (for detailed analysis)
            "h_components": h_components,
            "r_components": r_components,
            "c_components": c_components,
            "personal_condition_keys": personal_condition_keys,
            "family_condition_keys": family_condition_keys,
            
            # Validation
            "is_valid": is_valid,
            "validation_errors": validation_errors if validation_errors else None,
            
            # Metadata
            "age_years": age_years,
            "age_days": age_days,
            
            # Legacy compatibility
            "health_factor": b,
            "risk_factor": a,
            "comorbid_factor": c,
        }
        
        return result
        
    except Exception as e:
        logger.error(f"Unexpected error in compute_health_score_from_data: {str(e)}")
        raise
