from typing import Dict, Any, Optional
from .health_scorer_core import (
    calculate_health_score,
    normalize_health_factor,
    project_health_trajectory,
    calculate_health_age,
    calculate_health_delta,
    categorize_health_score,
    interpret_health_delta
)

class HealthScorer:
    """
    Main orchestrator for v0.2.0 health scoring using normalized formulas.
    
    This is a wrapper around health_scorer_core.py that integrates with the database
    and individual scorers.
    
    Combines:
    - Health Factor: H ∈ [0,1] from HealthFactorScorer (normalized from 0-70 scale)
    - Risk Factor: R ∈ [0,1] from RiskFactorScorer (normalized risk burden)
    - Comorbidity Factor: C ∈ [0,1] from ComorbidityFactorScorer (normalized Charlson)
    
    Mathematical model:
    ==================
    
    S = A · (H - R - C)
    
    Where:
    - S = health score ∈ [0,1]
    - A = age factor ∈ [0,1] (parabola representing age-related decline)
    - H = health factor ∈ [0,1]
    - R = risk factor ∈ [0,1]
    - C = comorbidity factor ∈ [0,1]
    
    See health_scorer_core.py for detailed formula documentation.
    """
    
    # Maximum raw health factor score (7 components × 10 points each)
    HEALTH_FACTOR_MAX = 70.0
    
    def __init__(
        self,
        health_factor_scorer,
        risk_factor_scorer,
        comorbidity_scorer
    ):
        self.health_factor_scorer = health_factor_scorer
        self.risk_factor_scorer = risk_factor_scorer
        self.comorbidity_scorer = comorbidity_scorer
    
    def score(self, survey_data: dict, age: int) -> dict:
        """
        Calculate comprehensive normalized health score.
        
        Args:
            survey_data: Survey data dict with keys: health, demographics, sex_country
            age: Current age in years
        
        Returns:
            Dict with:
                - health_score: S ∈ [0,1] final comprehensive score
                - health_score_category: Qualitative category (Excellent/Good/Fair/Poor/Very Poor)
                - age_factor: A ∈ [0,1] age-related decline
                - vertex_h: h (peak age)
                - vertex_k: k (peak multiplier)
                - coefficient_a: a (parabola curvature)
                - health_factor_raw: Raw health factor (0-70 scale)
                - health_factor_normalized: H ∈ [0,1]
                - risk_factor: R ∈ [0,1]
                - comorbidity_factor: C ∈ [0,1]
                - exercise_score: Exercise component (0-10)
                - nutrition_score: Nutrition component (0-10)
                - health_age: Estimated biological age
                - health_delta: Health age - chronological age
                - health_delta_interpretation: Qualitative interpretation of delta
        """
        print(f"\n=== DEBUG: HealthScorer.score (v0.2.0, age={age}) ===")
        
        # Step 1: Score health factor (returns raw score on 0-70 scale)
        health_factor_raw, exercise_score, nutrition_score, exercise_data = self.health_factor_scorer.score(survey_data)
        print(f"Health Factor (raw): {health_factor_raw:.2f} / {self.HEALTH_FACTOR_MAX}")
        print(f"  Exercise: {exercise_score:.2f}")
        print(f"  Nutrition: {nutrition_score:.2f}")
        
        # Normalize to [0,1]
        health_factor_normalized = normalize_health_factor(health_factor_raw, self.HEALTH_FACTOR_MAX)
        print(f"Health Factor (normalized H): {health_factor_normalized:.4f}")
        
        # Step 2: Score risk factor (returns normalized R ∈ [0,1])
        risk_factor = self.risk_factor_scorer.score(survey_data, exercise_data)
        print(f"Risk Factor (R): {risk_factor:.4f}")
        
        # Step 3: Score comorbidity (returns normalized C ∈ [0,1])
        comorbidity_factor, condition_keys = self.comorbidity_scorer.score(survey_data)
        print(f"Comorbidity Factor (C): {comorbidity_factor:.4f}")
        
        # Store condition_keys in survey_data for use by health_factor scorer (immune system logic)
        survey_data['personal_condition_keys'] = condition_keys
        
        # Step 4: Calculate comprehensive health score using core function
        core_result = calculate_health_score(
            age=age,
            health_factor=health_factor_normalized,
            risk_factor=risk_factor,
            comorbidity_factor=comorbidity_factor
        )
        
        health_score = core_result['health_score']
        age_factor = core_result['age_factor']
        print(f"Health Score (S): {health_score:.4f}")
        print(f"Age Factor (A): {age_factor:.4f}")
        
        # Step 5: Calculate health age and delta
        health_age = calculate_health_age(
            chronological_age=age,
            health_score=health_score
        )
        health_delta = health_age - age
        print(f"Health Age: {health_age:.1f} years (delta: {health_delta:+.1f} years)")
        
        # Step 6: Categorize score
        health_score_category = categorize_health_score(health_score)
        health_delta_interpretation = interpret_health_delta(health_delta)
        print(f"Category: {health_score_category}")
        print(f"Delta interpretation: {health_delta_interpretation}")
        
        return {
            # Final scores
            'health_score': health_score,
            'health_score_category': health_score_category,
            
            # Age-related factors
            'age_factor': age_factor,
            'vertex_h': core_result['vertex_h'],
            'vertex_k': core_result['vertex_k'],
            'coefficient_a': core_result['coefficient_a'],
            
            # Component scores
            'health_factor_raw': health_factor_raw,
            'health_factor_normalized': health_factor_normalized,
            'risk_factor': risk_factor,
            'comorbidity_factor': comorbidity_factor,
            
            # Sub-components
            'exercise_score': exercise_score,
            'nutrition_score': nutrition_score,
            
            # Health age metrics
            'health_age': health_age,
            'health_delta': health_delta,
            'health_delta_interpretation': health_delta_interpretation,
            
            # Debug info
            'base_score': core_result.get('base_score', 0),
        }
    
    def score_with_trajectory(
        self,
        survey_data: dict,
        age: int,
        start_age: int = 0,
        end_age: int = 100,
        step: int = 5
    ) -> dict:
        """
        Calculate health score with projected trajectory.
        
        This includes the standard score() result plus a projected trajectory
        showing how health score would change with age given current factors.
        
        Args:
            survey_data: Survey data dict
            age: Current age
            start_age: Starting age for projection, default 0
            end_age: Ending age for projection, default 100
            step: Age increment, default 5
        
        Returns:
            Dict with all score() keys plus:
                - trajectory: List of {age, health_score, age_factor} dicts
        """
        # Get standard score
        result = self.score(survey_data, age)
        
        # Calculate trajectory
        trajectory = project_health_trajectory(
            current_age=age,
            health_factor=result['health_factor_normalized'],
            risk_factor=result['risk_factor'],
            comorbidity_factor=result['comorbidity_factor'],
            start_age=start_age,
            end_age=end_age,
            step=step
        )
        
        result['trajectory'] = trajectory
        
        return result
    
    def compare_scenarios(
        self,
        survey_data: dict,
        age: int,
        scenarios: Dict[str, Dict[str, Any]]
    ) -> Dict[str, dict]:
        """
        Compare health scores under different scenarios.
        
        Useful for "what-if" analysis: "What if I quit smoking?", "What if I exercise more?"
        
        Args:
            survey_data: Base survey data
            age: Current age
            scenarios: Dict mapping scenario name to modifications
                Example: {
                    "Current": {},
                    "Quit Smoking": {"health": {12: "No, never smoked"}},
                    "More Exercise": {"health": {37: "5", 38: "1"}}
                }
        
        Returns:
            Dict mapping scenario name to score result
        """
        results = {}
        
        for scenario_name, modifications in scenarios.items():
            # Create modified survey data
            modified_data = self._apply_modifications(survey_data, modifications)
            
            # Calculate score for this scenario
            result = self.score(modified_data, age)
            results[scenario_name] = result
        
        return results
    
    def _apply_modifications(
        self,
        survey_data: dict,
        modifications: Dict[str, Dict[int, Any]]
    ) -> dict:
        """
        Apply modifications to survey data for scenario analysis.
        
        Args:
            survey_data: Original survey data
            modifications: Dict with keys like "health", "demographics" mapping to
                {question_key: new_value} dicts
        
        Returns:
            Modified copy of survey data
        """
        import copy
        modified = copy.deepcopy(survey_data)
        
        for section, updates in modifications.items():
            if section not in modified:
                modified[section] = {}
            modified[section].update(updates)
        
        return modified
