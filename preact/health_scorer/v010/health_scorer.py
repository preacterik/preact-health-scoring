from typing import Dict, Any, Optional
import math

class HealthScorer:
    """
    Main orchestrator for v0.1.0 health scoring using parabola model.
    
    Combines:
    - Health Factor (0-10): Assets from HealthFactorScorer
    - Risk Factor (<= 0): Negative values from RiskFactorScorer
    - Comorbidity Factor (>= 0): Charlson index from ComorbidityFactorScorer
    
    Mathematical model:
    ==================
    
    Parabola in vertex form: H(age) = a(age - h)^2 + k
    
    Where:
    - H(age) = health score at a given age
    - (h, k) = vertex coordinates (peak health age, peak health score)
    - a = coefficient determining parabola shape (negative for downward-opening)
    
    Vertex calculation:
    ------------------
    
    k (peak health score) = health_factor + risk_factor
    
    h (peak age) determined by:
    1. Base peak age: 30 years (biological optimum)
    2. Adjustments:
       - Education: +2 years per education level above high school
       - Exercise: +1 year per tier above minimal
       - Comorbidity: -5 years per unit of CHI
       - Smoking: -10 years if current smoker, -5 if former
       - Obesity: -3 years if BMI >= 30
    
    a (curvature) = -k / ((100 - h)^2)
    - Ensures H(100) ≈ 0 (health approaches zero at age 100)
    - More negative 'a' means steeper decline
    
    Final score:
    -----------
    
    health_score = a(age - h)^2 + k - CHI^2
    
    Where CHI^2 = (comorbidity_score + age_adjustment)^2 from Charlson Index
    """
    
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
        Calculate comprehensive health score using parabola model.
        
        Args:
            survey_data: Survey data dict with keys: health, demographics, sex_country
            age: Current age in years
        
        Returns:
            Dict with:
                - health_score: Final health score at current age
                - vertex_k: Peak health score (at optimal age)
                - vertex_h: Optimal age for peak health
                - coefficient_a: Parabola curvature
                - health_factor: Total health factor score (0-10 scale)
                - risk_factor: Total risk factor score (negative)
                - comorbidity_score: Charlson comorbidity score
                - chi_squared: CHI^2 value
                - exercise_score: Exercise component of health factor
                - nutrition_score: Nutrition component of health factor
        """
        print(f"\n=== DEBUG: HealthScorer.score (age={age}) ===")
        
        # Step 1: Score health factor
        health_factor, exercise_score, nutrition_score, exercise_data = self.health_factor_scorer.score(survey_data)
        print(f"Health Factor: {health_factor}")
        print(f"  Exercise: {exercise_score}")
        print(f"  Nutrition: {nutrition_score}")
        
        # Step 2: Score risk factor (using exercise data for BMI adjustment)
        risk_factor = self.risk_factor_scorer.score(survey_data, exercise_data)
        print(f"Risk Factor: {risk_factor}")
        
        # Step 3: Score comorbidity
        comorbidity_score, condition_keys = self.comorbidity_scorer.score(survey_data)
        print(f"Comorbidity Score: {comorbidity_score}")
        
        # Store condition_keys in survey_data for use by health_factor scorer (immune system logic)
        survey_data['personal_condition_keys'] = condition_keys
        
        # Step 4: Calculate CHI^2
        chi_squared = self._calculate_chi_squared(comorbidity_score, age)
        print(f"CHI^2: {chi_squared}")
        
        # Step 5: Calculate vertex coordinates
        vertex_k = health_factor + risk_factor
        print(f"Vertex k (peak health): {vertex_k}")
        
        vertex_h = self._calculate_peak_age(survey_data, comorbidity_score, age)
        print(f"Vertex h (peak age): {vertex_h}")
        
        # Step 6: Calculate parabola coefficient
        # a = -k / (100 - h)^2
        # Ensures H(100) ≈ 0
        denominator = (100.0 - vertex_h) ** 2
        if denominator == 0:
            # Edge case: if peak age is 100, use a small default
            coefficient_a = -0.01
        else:
            coefficient_a = -vertex_k / denominator
        
        print(f"Coefficient a: {coefficient_a}")
        
        # Step 7: Calculate health score at current age
        # H(age) = a(age - h)^2 + k - CHI^2
        health_score = coefficient_a * ((age - vertex_h) ** 2) + vertex_k - chi_squared
        print(f"Health Score at age {age}: {health_score}")
        
        return {
            'health_score': health_score,
            'vertex_k': vertex_k,
            'vertex_h': vertex_h,
            'coefficient_a': coefficient_a,
            'health_factor': health_factor,
            'risk_factor': risk_factor,
            'comorbidity_score': comorbidity_score,
            'chi_squared': chi_squared,
            'exercise_score': exercise_score,
            'nutrition_score': nutrition_score,
        }
    
    def _calculate_chi_squared(self, comorbidity_score: float, age: int) -> float:
        """
        Compute CHI^2 (Charlson Comorbidity Index squared) adjusted for age.
        
        Formula: CHI^2 = (comorbidity_score + age_adjustment)^2
        
        Age adjustment based on Charlson's original age weighting:
        - < 40: 0
        - 40-49: +1
        - 50-59: +2
        - 60-69: +3
        - 70-79: +4
        - 80+: +5
        """
        # Determine age adjustment
        if age < 40:
            age_adjustment = 0
        elif age < 50:
            age_adjustment = 1
        elif age < 60:
            age_adjustment = 2
        elif age < 70:
            age_adjustment = 3
        elif age < 80:
            age_adjustment = 4
        else:
            age_adjustment = 5
        
        # Calculate adjusted CHI
        adjusted_chi = comorbidity_score + age_adjustment
        
        # Square it
        chi_squared = adjusted_chi ** 2
        
        print(f"  CHI^2 calculation: ({comorbidity_score} + {age_adjustment})^2 = {chi_squared}")
        
        return chi_squared
    
    def _calculate_peak_age(self, survey_data: dict, comorbidity_score: float, current_age: int) -> float:
        """
        Calculate optimal age for peak health (vertex h).
        
        Base peak age: 30 years (biological optimum)
        
        Adjustments:
        - Education: +2 years per education level above high school
        - Exercise: +1 year per tier above minimal
        - Comorbidity: -5 years per unit of CHI
        - Smoking: -10 years if current smoker, -5 if former
        - Obesity: -3 years if BMI >= 30
        
        Final peak age is clamped to range [20, 50] to ensure realistic values.
        """
        base_peak_age = 30.0
        print(f"  Peak age calculation: base = {base_peak_age}")
        
        health_responses = survey_data.get("health", {})
        demographics_responses = survey_data.get("demographics", {})
        
        # Education adjustment
        education = self.health_factor_scorer._get_response(health_responses, "education")
        education_adjustment = self._education_adjustment(education)
        print(f"    Education adjustment: {education_adjustment}")
        
        # Exercise adjustment
        exercise = self.health_factor_scorer._get_response(health_responses, "exercise")
        exercise_days = self.health_factor_scorer._get_response(health_responses, "exercisedayperweek", 0)
        exercise_amount = self.health_factor_scorer._get_response(health_responses, "exerciseamount")
        exercise_adjustment = self._exercise_adjustment(exercise, exercise_days, exercise_amount)
        print(f"    Exercise adjustment: {exercise_adjustment}")
        
        # Comorbidity adjustment
        comorbidity_adjustment = -5.0 * comorbidity_score
        print(f"    Comorbidity adjustment: {comorbidity_adjustment}")
        
        # Smoking adjustment
        smoking = self.risk_factor_scorer._get_response(health_responses, "smoking")
        smoking_adjustment = self._smoking_adjustment(smoking)
        print(f"    Smoking adjustment: {smoking_adjustment}")
        
        # BMI (obesity) adjustment
        weight = self.risk_factor_scorer._get_response(demographics_responses, "weight")
        height = self.risk_factor_scorer._get_response(demographics_responses, "height")
        bmi_adjustment = self._bmi_adjustment(weight, height)
        print(f"    BMI adjustment: {bmi_adjustment}")
        
        # Calculate peak age
        peak_age = (
            base_peak_age +
            education_adjustment +
            exercise_adjustment +
            comorbidity_adjustment +
            smoking_adjustment +
            bmi_adjustment
        )
        
        # Clamp to realistic range [20, 50]
        # Can't have peak health before 20 or after 50
        peak_age = max(20.0, min(50.0, peak_age))
        
        # Ensure peak age is not before current age (if user is already past typical peak)
        # This prevents negative (age - h) terms when user is older
        if current_age > peak_age:
            peak_age = min(current_age, 50.0)  # Use current age but cap at 50
            print(f"    Adjusted peak age to current age: {peak_age}")
        
        print(f"  Final peak age: {peak_age}")
        return peak_age
    
    def _education_adjustment(self, education: Any) -> float:
        """
        Calculate peak age adjustment from education level.
        
        Returns +2 years per level above high school.
        """
        if education is None:
            return 0.0
        
        val = str(education).strip().lower()
        
        # Map education to tier (0 = elementary, 5 = PhD)
        if "phd" in val or "professional degree" in val:
            tier = 5
        elif "master" in val or "post-graduate" in val or "postgraduate" in val:
            tier = 4
        elif "college" in val or "university" in val or "bachelor" in val:
            tier = 3
        elif "high school" in val or "a level" in val:
            tier = 2  # Baseline
        elif "middle school" in val or "secondary" in val:
            tier = 1
        elif "elementary" in val or "primary" in val:
            tier = 0
        else:
            tier = 2  # Default to high school
        
        # High school (tier 2) is baseline (0 adjustment)
        # Each tier above = +2 years
        adjustment = (tier - 2) * 2.0
        return adjustment
    
    def _exercise_adjustment(self, exercise: Any, exercise_days: Any, exercise_amount: Any) -> float:
        """
        Calculate peak age adjustment from exercise level.
        
        Returns +1 year per tier above minimal.
        
        Tiers (from health_factor_scorer logic):
        0: No exercise
        1: < 0.5 hrs/week
        2: 0.5-1.5 hrs/week
        3: 1.5-2.5 hrs/week
        4: 2.5-3.5 hrs/week
        5: >= 3.5 hrs/week
        """
        if exercise is None:
            return 0.0
        
        exercise_val = str(exercise).strip().lower()
        
        # No exercise
        if exercise_val == "no":
            return 0.0
        
        # Calculate weekly hours
        try:
            days = float(exercise_days) if exercise_days is not None else 0
        except (ValueError, TypeError):
            days = 0
        
        hours_per_session = self.health_factor_scorer._parse_exercise_amount(exercise_amount)
        weekly_hours = days * hours_per_session
        
        # Determine tier
        if weekly_hours >= 3.5:
            tier = 5
        elif weekly_hours >= 2.5:
            tier = 4
        elif weekly_hours >= 1.5:
            tier = 3
        elif weekly_hours >= 0.5:
            tier = 2
        elif weekly_hours > 0:
            tier = 1
        else:
            tier = 0
        
        # Tier 1 is baseline (minimal), each tier above = +1 year
        adjustment = (tier - 1) * 1.0
        
        # If "not currently" exercising, reduce adjustment by 75%
        if exercise_val == "not currently":
            adjustment *= 0.25
        
        return adjustment
    
    def _smoking_adjustment(self, smoking: Any) -> float:
        """
        Calculate peak age adjustment from smoking status.
        
        Returns:
        - Current smoker: -10 years
        - Former smoker: -5 years
        - Never smoked: 0 years
        """
        if smoking is None:
            return 0.0
        
        val = str(smoking).strip().lower()
        
        # Never smoked
        if "never" in val or val == "no":
            return 0.0
        
        # Former smoker
        if "former" in val or "used to" in val or "quit" in val:
            return -5.0
        
        # Current smoker
        if "yes" in val or "current" in val:
            return -10.0
        
        return 0.0
    
    def _bmi_adjustment(self, weight: Any, height: Any) -> float:
        """
        Calculate peak age adjustment from BMI (obesity).
        
        Returns:
        - BMI >= 30 (obese): -3 years
        - BMI < 30: 0 years
        """
        if weight is None or height is None:
            return 0.0
        
        try:
            weight_kg = float(weight)
            height_cm = float(height)
        except (ValueError, TypeError):
            return 0.0
        
        if weight_kg <= 0 or height_cm <= 0:
            return 0.0
        
        # Calculate BMI
        height_m = height_cm / 100.0
        bmi = weight_kg / (height_m ** 2)
        
        # Check for obesity
        if bmi >= 30.0:
            return -3.0
        
        return 0.0
