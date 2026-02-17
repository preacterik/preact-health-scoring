from typing import Dict, Any, Optional
import math

class RiskFactorScorer:
    """
    Scores risk factors (smoking, alcohol, BMI) using parabola-normalized formulas.
    
    This scorer returns NEGATIVE values to represent risk burden.
    The parabola model in health_scorer.py will deduct these from the health score.
    
    Question structure (from actual survey):
    - smoking (q12): "Yes, current smoker" / "Former smoker" / "No, never smoked" / "I'd prefer not to answer"
    - smokingperday (q13): Number of cigarettes per day (if current smoker)
    - alcohol (q14): "Yes" / "No" / "I'd prefer not to answer"
    - alcoholperweek (q15): Number of standard drinks per week
    - weight (q30): Weight in kg
    - height (q31): Height in cm
    
    BMI calculation uses:
    - weight, height from demographics
    - exercise data from health_factor scorer (used to adjust BMI risk by activity level)
    """
    
    def __init__(
        self,
        question_map: Dict[str, int],
        question_options: Dict[str, Dict[str, Any]] = None
    ):
        self.question_map = question_map
        self.question_options = question_options or {}

    def _get_question_key(self, question_id: str) -> Optional[int]:
        """Get the numeric question_key for a given question_id."""
        return self.question_map.get(question_id)

    def _get_response(self, responses: Dict[int, Any], question_id: str, default: Any = None) -> Any:
        """Return the coerced response for a logical question_id using the question_map."""
        q_key = self._get_question_key(question_id)
        if q_key is None:
            return default
        return responses.get(q_key, default)

    def score(self, survey_data: dict, exercise_data: dict = None) -> float:
        """
        Compute total risk factor score (NEGATIVE value).
        
        Args:
            survey_data: Survey data dict with keys: health, demographics, sex_country
            exercise_data: Dict with exercise info (from health_factor scorer):
                {
                    'do': "Yes" / "No" / "Not currently",
                    'days': number of days per week (0-7),
                    'amount': exercise amount per session
                }
        
        Returns:
            Negative risk score
        """
        print(f"\n=== DEBUG: RiskFactorScorer.score ===")
        health_responses = survey_data.get("health", {})
        demographics_responses = survey_data.get("demographics", {})
        sex = survey_data.get("sex_country", {}).get("sex")
        
        print(f"Health responses: {list(health_responses.keys())}")
        print(f"Demographics responses: {list(demographics_responses.keys())}")
        print(f"Sex: {sex}")
        print(f"Exercise data: {exercise_data}")
        
        # Calculate individual risk components (all negative)
        smoking_risk = self._smoking_risk(health_responses)
        print(f"  Smoking risk: {smoking_risk}")
        
        alcohol_risk = self._alcohol_risk(health_responses, sex)
        print(f"  Alcohol risk: {alcohol_risk}")
        
        bmi_risk = self._bmi_risk(demographics_responses, exercise_data)
        print(f"  BMI risk: {bmi_risk}")
        
        # Total risk (sum of negative values)
        total_risk = smoking_risk + alcohol_risk + bmi_risk
        print(f"Total Risk Factor: {total_risk}")
        
        return total_risk
    
    def _smoking_risk(self, responses: Dict[int, Any]) -> float:
        """
        Score smoking risk (NEGATIVE value).
        
        Formula based on parabola normalization:
        - Never smoked: 0
        - Former smoker: -2.5
        - Current smoker: -(2.5 + cigarettes_per_day * 0.5)
        
        Max risk: -2.5 - (40 * 0.5) = -22.5 for 40 cigarettes/day
        """
        smoking = self._get_response(responses, "smoking")
        print(f"    _smoking_risk: raw value = {smoking}")
        if smoking is None:
            print(f"    _smoking_risk: returning 0.0 (None)")
            return 0.0

        val = str(smoking).strip().lower()
        
        # Never smoked
        if "never" in val or val == "no":
            print(f"    _smoking_risk: '{val}' -> 0.0 (never smoked)")
            return 0.0
        
        # Former smoker
        if "former" in val or "used to" in val or "quit" in val:
            print(f"    _smoking_risk: '{val}' -> -2.5 (former smoker)")
            return -2.5
        
        # Current smoker
        if "yes" in val or "current" in val:
            # Get cigarettes per day
            cigarettes_per_day = self._get_response(responses, "smokingperday", 0)
            print(f"    _smoking_risk: cigarettes_per_day = {cigarettes_per_day}")
            try:
                cigs = float(cigarettes_per_day)
            except (ValueError, TypeError) as e:
                print(f"    _smoking_risk: failed to convert cigarettes_per_day to float: {e}, using 0")
                cigs = 0
            
            # Cap at 40 cigarettes/day (2 packs)
            cigs = min(cigs, 40)
            
            # Formula: -(2.5 + cigs * 0.5)
            risk = -(2.5 + cigs * 0.5)
            print(f"    _smoking_risk: '{val}' + {cigs} cigs/day -> {risk}")
            return risk
        
        # Prefer not to answer - assume some risk
        print(f"    _smoking_risk: '{val}' -> -1.0 (prefer not to answer)")
        return -1.0
    
    def _alcohol_risk(self, responses: Dict[int, Any], sex: Optional[str]) -> float:
        """
        Score alcohol risk (NEGATIVE value) using gender-specific thresholds.
        
        WHO/CDC guidelines:
        - Men: > 14 drinks/week is high risk
        - Women: > 7 drinks/week is high risk
        
        Formula based on parabola normalization:
        - No drinking: 0
        - Moderate (within guidelines): -1.0
        - High (exceeds guidelines): -(1.0 + excess_drinks * 0.3)
        
        Max risk: -1.0 - (30 * 0.3) = -10.0 for 30 excess drinks/week
        """
        alcohol = self._get_response(responses, "alcohol")
        print(f"    _alcohol_risk: raw value = {alcohol}, sex = {sex}")
        if alcohol is None:
            print(f"    _alcohol_risk: returning 0.0 (None)")
            return 0.0

        val = str(alcohol).strip().lower()
        
        # No drinking
        if val == "no":
            print(f"    _alcohol_risk: '{val}' -> 0.0 (no drinking)")
            return 0.0
        
        # Drinking
        if val == "yes":
            # Get drinks per week
            drinks_per_week = self._get_response(responses, "alcoholperweek", 0)
            print(f"    _alcohol_risk: drinks_per_week = {drinks_per_week}")
            try:
                drinks = float(drinks_per_week)
            except (ValueError, TypeError) as e:
                print(f"    _alcohol_risk: failed to convert drinks_per_week to float: {e}, using 0")
                drinks = 0
            
            # Determine gender-specific threshold
            if sex is None:
                print(f"    _alcohol_risk: sex is None, using male threshold (14)")
                threshold = 14
            else:
                gender = str(sex).strip().lower()
                if gender == "female":
                    threshold = 7
                    print(f"    _alcohol_risk: female threshold = 7")
                else:  # Male or other
                    threshold = 14
                    print(f"    _alcohol_risk: male/other threshold = 14")
            
            # Calculate risk
            if drinks <= threshold:
                # Moderate drinking
                risk = -1.0
                print(f"    _alcohol_risk: {drinks} drinks/week <= {threshold} threshold -> {risk} (moderate)")
            else:
                # High risk drinking
                excess = drinks - threshold
                # Cap excess at 30 drinks/week
                excess = min(excess, 30)
                risk = -(1.0 + excess * 0.3)
                print(f"    _alcohol_risk: {drinks} drinks/week > {threshold} threshold, excess={excess} -> {risk} (high)")
            
            return risk
        
        # Prefer not to answer - assume some risk
        print(f"    _alcohol_risk: '{val}' -> -0.5 (prefer not to answer)")
        return -0.5
    
    def _bmi_risk(self, responses: Dict[int, Any], exercise_data: dict = None) -> float:
        """
        Score BMI risk (NEGATIVE value) adjusted for physical activity.
        
        BMI categories (WHO):
        - < 18.5: Underweight
        - 18.5-24.9: Normal
        - 25.0-29.9: Overweight
        - 30.0-34.9: Obese Class I
        - 35.0-39.9: Obese Class II
        - >= 40.0: Obese Class III
        
        Formula based on parabola normalization with activity adjustment:
        1. Calculate BMI = weight_kg / (height_m)^2
        2. Determine base risk from BMI category
        3. Adjust risk based on exercise level
        
        Base risk (before exercise adjustment):
        - Normal (18.5-24.9): 0
        - Underweight (< 18.5): -1.0 - (18.5 - BMI) * 0.5
        - Overweight (25.0-29.9): -(BMI - 24.9) * 0.4
        - Obese I (30.0-34.9): -2.0 - (BMI - 30.0) * 0.6
        - Obese II (35.0-39.9): -5.0 - (BMI - 35.0) * 0.8
        - Obese III (>= 40.0): -9.0 - (BMI - 40.0) * 1.0
        
        Exercise adjustment multiplier (applied to risk):
        - High activity (>= 3.5 hrs/week): 0.7 (30% reduction)
        - Moderate activity (1.5-3.5 hrs/week): 0.85 (15% reduction)
        - Low activity (0.5-1.5 hrs/week): 0.95 (5% reduction)
        - Minimal activity (< 0.5 hrs/week): 1.0 (no reduction)
        """
        weight = self._get_response(responses, "weight")
        height = self._get_response(responses, "height")
        
        print(f"    _bmi_risk: weight={weight}, height={height}")
        
        if weight is None or height is None:
            print(f"    _bmi_risk: missing weight or height, returning 0.0")
            return 0.0
        
        try:
            weight_kg = float(weight)
            height_cm = float(height)
        except (ValueError, TypeError) as e:
            print(f"    _bmi_risk: failed to convert weight/height to float: {e}, returning 0.0")
            return 0.0
        
        # Validate ranges
        if weight_kg <= 0 or height_cm <= 0:
            print(f"    _bmi_risk: invalid weight or height (<=0), returning 0.0")
            return 0.0
        
        # Calculate BMI
        height_m = height_cm / 100.0
        bmi = weight_kg / (height_m ** 2)
        print(f"    _bmi_risk: BMI = {bmi:.2f}")
        
        # Determine base risk from BMI
        if bmi < 18.5:
            # Underweight
            deficit = 18.5 - bmi
            base_risk = -(1.0 + deficit * 0.5)
            category = "Underweight"
        elif bmi < 25.0:
            # Normal
            base_risk = 0.0
            category = "Normal"
        elif bmi < 30.0:
            # Overweight
            excess = bmi - 24.9
            base_risk = -(excess * 0.4)
            category = "Overweight"
        elif bmi < 35.0:
            # Obese Class I
            excess = bmi - 30.0
            base_risk = -(2.0 + excess * 0.6)
            category = "Obese I"
        elif bmi < 40.0:
            # Obese Class II
            excess = bmi - 35.0
            base_risk = -(5.0 + excess * 0.8)
            category = "Obese II"
        else:
            # Obese Class III
            excess = bmi - 40.0
            base_risk = -(9.0 + excess * 1.0)
            category = "Obese III"
        
        print(f"    _bmi_risk: category={category}, base_risk={base_risk:.2f}")
        
        # Calculate exercise adjustment multiplier
        exercise_multiplier = 1.0  # Default: no adjustment
        
        if exercise_data is not None:
            exercise_do = exercise_data.get('do', 'No')
            exercise_days = exercise_data.get('days', 0)
            exercise_amount = exercise_data.get('amount')
            
            print(f"    _bmi_risk: exercise_do={exercise_do}, days={exercise_days}, amount={exercise_amount}")
            
            # Only adjust if currently exercising
            if str(exercise_do).strip().lower() == "yes":
                # Calculate weekly exercise hours
                try:
                    days = float(exercise_days) if exercise_days is not None else 0
                except (ValueError, TypeError):
                    days = 0
                
                hours_per_session = self._parse_exercise_amount(exercise_amount)
                weekly_hours = days * hours_per_session
                
                print(f"    _bmi_risk: weekly_hours={weekly_hours}")
                
                # Determine adjustment multiplier
                if weekly_hours >= 3.5:
                    exercise_multiplier = 0.7  # High activity: 30% reduction
                    activity_level = "High"
                elif weekly_hours >= 1.5:
                    exercise_multiplier = 0.85  # Moderate activity: 15% reduction
                    activity_level = "Moderate"
                elif weekly_hours >= 0.5:
                    exercise_multiplier = 0.95  # Low activity: 5% reduction
                    activity_level = "Low"
                else:
                    exercise_multiplier = 1.0  # Minimal activity: no reduction
                    activity_level = "Minimal"
                
                print(f"    _bmi_risk: activity_level={activity_level}, multiplier={exercise_multiplier}")
            else:
                print(f"    _bmi_risk: not currently exercising, multiplier=1.0")
        else:
            print(f"    _bmi_risk: no exercise data, multiplier=1.0")
        
        # Apply exercise adjustment to base risk
        adjusted_risk = base_risk * exercise_multiplier
        print(f"    _bmi_risk: adjusted_risk = {base_risk:.2f} * {exercise_multiplier} = {adjusted_risk:.2f}")
        
        return adjusted_risk
    
    def _parse_exercise_amount(self, exercise_amount: Any) -> float:
        """
        Parse exercise_amount (q38) to hours per session.
        Options: "Less than 15 minutes", "0.25", "0.5", "1", "2", "More than 2 hours per day"
        """
        if exercise_amount is None:
            return 0.0
        
        val = str(exercise_amount).strip()
        
        # Direct string matches
        if val == "Less than 15 minutes":
            return 0.25
        elif val == "More than 2 hours per day":
            return 2.5
        
        # Try direct numeric parsing
        try:
            return float(val)
        except ValueError:
            return 0.0


# Helper functions for risk interpretation

def categorize_smoking_risk(smoking_risk: float) -> str:
    """
    Categorize smoking risk burden.
    
    Args:
        smoking_risk: Negative smoking risk score
    
    Returns:
        Risk category string
    """
    if smoking_risk == 0:
        return "None"
    elif smoking_risk >= -2.5:
        return "Former Smoker"
    elif smoking_risk >= -10:
        return "Light to Moderate"
    elif smoking_risk >= -20:
        return "Heavy"
    else:
        return "Very Heavy"


def categorize_alcohol_risk(alcohol_risk: float) -> str:
    """
    Categorize alcohol risk burden.
    
    Args:
        alcohol_risk: Negative alcohol risk score
    
    Returns:
        Risk category string
    """
    if alcohol_risk == 0:
        return "None"
    elif alcohol_risk >= -1.0:
        return "Moderate"
    elif alcohol_risk >= -5.0:
        return "High"
    else:
        return "Very High"


def categorize_bmi_risk(bmi_risk: float) -> str:
    """
    Categorize BMI risk burden.
    
    Args:
        bmi_risk: Negative BMI risk score
    
    Returns:
        Risk category string
    """
    if bmi_risk == 0:
        return "Normal"
    elif bmi_risk >= -2.0:
        return "Low"
    elif bmi_risk >= -5.0:
        return "Moderate"
    elif bmi_risk >= -9.0:
        return "High"
    else:
        return "Very High"
