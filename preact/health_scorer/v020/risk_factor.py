from typing import Dict, Any, Optional
import math

class RiskFactorScorer:
    """
    Scores risk factors (smoking, alcohol, BMI) using normalized formulas.
    
    This is the v0.2.0 redesigned version that returns R ∈ [0,1] where:
    - 0 = no risk burden
    - 1 = maximum risk burden
    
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
    
    Risk scoring uses GBD (Global Burden of Disease) weights:
    - Smoking: ~8% of global DALYs (Disability-Adjusted Life Years)
    - Alcohol: ~5% of global DALYs
    - High BMI: ~7% of global DALYs
    
    Total risk normalized to [0,1] with R_MAX = sum of max individual risks
    """
    
    # Maximum risk values for normalization (based on GBD burden estimates)
    # These represent the "worst case" scenario for each risk factor
    SMOKING_MAX = 0.40   # Max smoking risk (2+ packs/day current smoker)
    ALCOHOL_MAX = 0.30   # Max alcohol risk (heavy drinking, 30+ drinks/week over threshold)
    BMI_MAX = 0.35       # Max BMI risk (severe obesity, BMI >= 45)
    
    # Total maximum combined risk
    R_MAX = SMOKING_MAX + ALCOHOL_MAX + BMI_MAX  # = 1.05, will normalize to ensure R ≤ 1
    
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
        Compute total normalized risk factor score R ∈ [0,1].
        
        Args:
            survey_data: Survey data dict with keys: health, demographics, sex_country
            exercise_data: Dict with exercise info (from health_factor scorer):
                {
                    'do': "Yes" / "No" / "Not currently",
                    'days': number of days per week (0-7),
                    'amount': exercise amount per session
                }
        
        Returns:
            R ∈ [0,1] where 0 = no risk, 1 = maximum risk burden
        """
        print(f"\n=== DEBUG: RiskFactorScorer.score (v0.2.0 normalized) ===")
        health_responses = survey_data.get("health", {})
        demographics_responses = survey_data.get("demographics", {})
        sex = survey_data.get("sex_country", {}).get("sex")
        
        print(f"Health responses: {list(health_responses.keys())}")
        print(f"Demographics responses: {list(demographics_responses.keys())}")
        print(f"Sex: {sex}")
        print(f"Exercise data: {exercise_data}")
        
        # Calculate individual normalized risk components (all in [0, R_MAX_component])
        smoking_risk = self._smoking_risk_normalized(health_responses)
        print(f"  Smoking risk (normalized): {smoking_risk:.4f} (max={self.SMOKING_MAX})")
        
        alcohol_risk = self._alcohol_risk_normalized(health_responses, sex)
        print(f"  Alcohol risk (normalized): {alcohol_risk:.4f} (max={self.ALCOHOL_MAX})")
        
        bmi_risk = self._bmi_risk_normalized(demographics_responses, exercise_data)
        print(f"  BMI risk (normalized): {bmi_risk:.4f} (max={self.BMI_MAX})")
        
        # Sum all risk components
        total_risk_raw = smoking_risk + alcohol_risk + bmi_risk
        print(f"  Total risk (raw): {total_risk_raw:.4f}")
        
        # Normalize to [0, 1]
        # R_MAX is slightly > 1 to allow for extreme cases, so we cap at 1.0
        total_risk_normalized = min(1.0, total_risk_raw / self.R_MAX)
        print(f"Total Risk Factor (R): {total_risk_normalized:.4f}")
        
        return total_risk_normalized
    
    def _smoking_risk_normalized(self, responses: Dict[int, Any]) -> float:
        """
        Score smoking risk normalized to [0, SMOKING_MAX].
        
        Formula based on GBD burden (~8% of DALYs):
        - Never smoked: 0
        - Former smoker: 0.10 (residual risk, ~25% of max)
        - Current smoker: 0.10 + (cigarettes_per_day / 40) * 0.30
        
        Max risk: 0.10 + (40/40) * 0.30 = 0.40 for 40+ cigarettes/day (2 packs)
        """
        smoking = self._get_response(responses, "smoking")
        print(f"    _smoking_risk_normalized: raw value = {smoking}")
        if smoking is None:
            print(f"    _smoking_risk_normalized: returning 0.0 (None)")
            return 0.0

        val = str(smoking).strip().lower()
        
        # Never smoked
        if "never" in val or val == "no":
            print(f"    _smoking_risk_normalized: '{val}' -> 0.0 (never smoked)")
            return 0.0
        
        # Former smoker
        if "former" in val or "used to" in val or "quit" in val:
            risk = 0.10  # Residual risk
            print(f"    _smoking_risk_normalized: '{val}' -> {risk:.4f} (former smoker)")
            return risk
        
        # Current smoker
        if "yes" in val or "current" in val:
            # Get cigarettes per day
            cigarettes_per_day = self._get_response(responses, "smokingperday", 0)
            print(f"    _smoking_risk_normalized: cigarettes_per_day = {cigarettes_per_day}")
            try:
                cigs = float(cigarettes_per_day)
            except (ValueError, TypeError) as e:
                print(f"    _smoking_risk_normalized: failed to convert cigarettes_per_day to float: {e}, using 0")
                cigs = 0
            
            # Cap at 40 cigarettes/day (2 packs)
            cigs = min(cigs, 40)
            
            # Formula: 0.10 + (cigs/40) * 0.30
            risk = 0.10 + (cigs / 40.0) * 0.30
            print(f"    _smoking_risk_normalized: '{val}' + {cigs} cigs/day -> {risk:.4f}")
            return risk
        
        # Prefer not to answer - assume moderate risk
        risk = 0.15
        print(f"    _smoking_risk_normalized: '{val}' -> {risk:.4f} (prefer not to answer)")
        return risk
    
    def _alcohol_risk_normalized(self, responses: Dict[int, Any], sex: Optional[str]) -> float:
        """
        Score alcohol risk normalized to [0, ALCOHOL_MAX] using gender-specific thresholds.
        
        WHO/CDC guidelines:
        - Men: > 14 drinks/week is high risk
        - Women: > 7 drinks/week is high risk
        
        Formula based on GBD burden (~5% of DALYs):
        - No drinking: 0
        - Moderate (within guidelines): 0.05
        - High (exceeds guidelines): 0.05 + (excess_drinks / 30) * 0.25
        
        Max risk: 0.05 + (30/30) * 0.25 = 0.30 for 30+ excess drinks/week
        """
        alcohol = self._get_response(responses, "alcohol")
        print(f"    _alcohol_risk_normalized: raw value = {alcohol}, sex = {sex}")
        if alcohol is None:
            print(f"    _alcohol_risk_normalized: returning 0.0 (None)")
            return 0.0

        val = str(alcohol).strip().lower()
        
        # No drinking
        if val == "no":
            print(f"    _alcohol_risk_normalized: '{val}' -> 0.0 (no drinking)")
            return 0.0
        
        # Drinking
        if val == "yes":
            # Get drinks per week
            drinks_per_week = self._get_response(responses, "alcoholperweek", 0)
            print(f"    _alcohol_risk_normalized: drinks_per_week = {drinks_per_week}")
            try:
                drinks = float(drinks_per_week)
            except (ValueError, TypeError) as e:
                print(f"    _alcohol_risk_normalized: failed to convert drinks_per_week to float: {e}, using 0")
                drinks = 0
            
            # Determine gender-specific threshold
            if sex is None:
                print(f"    _alcohol_risk_normalized: sex is None, using male threshold (14)")
                threshold = 14
            else:
                gender = str(sex).strip().lower()
                if gender == "female":
                    threshold = 7
                    print(f"    _alcohol_risk_normalized: female threshold = 7")
                else:  # Male or other
                    threshold = 14
                    print(f"    _alcohol_risk_normalized: male/other threshold = 14")
            
            # Calculate risk
            if drinks <= threshold:
                # Moderate drinking - small baseline risk
                risk = 0.05
                print(f"    _alcohol_risk_normalized: {drinks} drinks/week <= {threshold} threshold -> {risk:.4f} (moderate)")
            else:
                # High risk drinking
                excess = drinks - threshold
                # Cap excess at 30 drinks/week
                excess = min(excess, 30)
                risk = 0.05 + (excess / 30.0) * 0.25
                print(f"    _alcohol_risk_normalized: {drinks} drinks/week > {threshold} threshold, excess={excess} -> {risk:.4f} (high)")
            
            return risk
        
        # Prefer not to answer - assume low-moderate risk
        risk = 0.10
        print(f"    _alcohol_risk_normalized: '{val}' -> {risk:.4f} (prefer not to answer)")
        return risk
    
    def _bmi_risk_normalized(self, responses: Dict[int, Any], exercise_data: dict = None) -> float:
        """
        Score BMI risk normalized to [0, BMI_MAX] adjusted for physical activity.
        
        BMI categories (WHO):
        - < 18.5: Underweight
        - 18.5-24.9: Normal
        - 25.0-29.9: Overweight
        - 30.0-34.9: Obese Class I
        - 35.0-39.9: Obese Class II
        - >= 40.0: Obese Class III
        
        Formula based on GBD burden (~7% of DALYs) with activity adjustment:
        1. Calculate BMI = weight_kg / (height_m)^2
        2. Determine base risk from BMI category
        3. Adjust risk based on exercise level
        
        Base risk (before exercise adjustment):
        - Normal (18.5-24.9): 0
        - Underweight (< 18.5): 0.05 + (18.5 - BMI) * 0.02
        - Overweight (25.0-29.9): (BMI - 24.9) * 0.015
        - Obese I (30.0-34.9): 0.075 + (BMI - 30.0) * 0.02
        - Obese II (35.0-39.9): 0.175 + (BMI - 35.0) * 0.025
        - Obese III (>= 40.0): 0.30 + (BMI - 40.0) * 0.01 (cap at 0.35)
        
        Exercise adjustment multiplier (applied to risk):
        - High activity (>= 3.5 hrs/week): 0.7 (30% reduction)
        - Moderate activity (1.5-3.5 hrs/week): 0.85 (15% reduction)
        - Low activity (0.5-1.5 hrs/week): 0.95 (5% reduction)
        - Minimal activity (< 0.5 hrs/week): 1.0 (no reduction)
        """
        weight = self._get_response(responses, "weight")
        height = self._get_response(responses, "height")
        
        print(f"    _bmi_risk_normalized: weight={weight}, height={height}")
        
        if weight is None or height is None:
            print(f"    _bmi_risk_normalized: missing weight or height, returning 0.0")
            return 0.0
        
        try:
            weight_kg = float(weight)
            height_cm = float(height)
        except (ValueError, TypeError) as e:
            print(f"    _bmi_risk_normalized: failed to convert weight/height to float: {e}, returning 0.0")
            return 0.0
        
        # Validate ranges
        if weight_kg <= 0 or height_cm <= 0:
            print(f"    _bmi_risk_normalized: invalid weight or height (<=0), returning 0.0")
            return 0.0
        
        # Calculate BMI
        height_m = height_cm / 100.0
        bmi = weight_kg / (height_m ** 2)
        print(f"    _bmi_risk_normalized: BMI = {bmi:.2f}")
        
        # Determine base risk from BMI
        if bmi < 18.5:
            # Underweight
            deficit = 18.5 - bmi
            base_risk = 0.05 + deficit * 0.02
            base_risk = min(base_risk, 0.15)  # Cap underweight risk at 0.15
            category = "Underweight"
        elif bmi < 25.0:
            # Normal
            base_risk = 0.0
            category = "Normal"
        elif bmi < 30.0:
            # Overweight
            excess = bmi - 24.9
            base_risk = excess * 0.015
            category = "Overweight"
        elif bmi < 35.0:
            # Obese Class I
            excess = bmi - 30.0
            base_risk = 0.075 + excess * 0.02
            category = "Obese I"
        elif bmi < 40.0:
            # Obese Class II
            excess = bmi - 35.0
            base_risk = 0.175 + excess * 0.025
            category = "Obese II"
        else:
            # Obese Class III
            excess = bmi - 40.0
            base_risk = 0.30 + excess * 0.01
            base_risk = min(base_risk, 0.35)  # Cap at BMI_MAX
            category = "Obese III"
        
        print(f"    _bmi_risk_normalized: category={category}, base_risk={base_risk:.4f}")
        
        # Calculate exercise adjustment multiplier
        exercise_multiplier = 1.0  # Default: no adjustment
        
        if exercise_data is not None:
            exercise_do = exercise_data.get('do', 'No')
            exercise_days = exercise_data.get('days', 0)
            exercise_amount = exercise_data.get('amount')
            
            print(f"    _bmi_risk_normalized: exercise_do={exercise_do}, days={exercise_days}, amount={exercise_amount}")
            
            # Only adjust if currently exercising
            if str(exercise_do).strip().lower() == "yes":
                # Calculate weekly exercise hours
                try:
                    days = float(exercise_days) if exercise_days is not None else 0
                except (ValueError, TypeError):
                    days = 0
                
                hours_per_session = self._parse_exercise_amount(exercise_amount)
                weekly_hours = days * hours_per_session
                
                print(f"    _bmi_risk_normalized: weekly_hours={weekly_hours}")
                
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
                
                print(f"    _bmi_risk_normalized: activity_level={activity_level}, multiplier={exercise_multiplier}")
            else:
                print(f"    _bmi_risk_normalized: not currently exercising, multiplier=1.0")
        else:
            print(f"    _bmi_risk_normalized: no exercise data, multiplier=1.0")
        
        # Apply exercise adjustment to base risk
        adjusted_risk = base_risk * exercise_multiplier
        print(f"    _bmi_risk_normalized: adjusted_risk = {base_risk:.4f} * {exercise_multiplier} = {adjusted_risk:.4f}")
        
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
        smoking_risk: Normalized smoking risk score [0, SMOKING_MAX=0.40]
    
    Returns:
        Risk category string
    """
    if smoking_risk == 0:
        return "None"
    elif smoking_risk <= 0.10:
        return "Former Smoker"
    elif smoking_risk <= 0.20:
        return "Light to Moderate"
    elif smoking_risk <= 0.30:
        return "Heavy"
    else:
        return "Very Heavy"


def categorize_alcohol_risk(alcohol_risk: float) -> str:
    """
    Categorize alcohol risk burden.
    
    Args:
        alcohol_risk: Normalized alcohol risk score [0, ALCOHOL_MAX=0.30]
    
    Returns:
        Risk category string
    """
    if alcohol_risk == 0:
        return "None"
    elif alcohol_risk <= 0.05:
        return "Moderate"
    elif alcohol_risk <= 0.15:
        return "High"
    else:
        return "Very High"


def categorize_bmi_risk(bmi_risk: float) -> str:
    """
    Categorize BMI risk burden.
    
    Args:
        bmi_risk: Normalized BMI risk score [0, BMI_MAX=0.35]
    
    Returns:
        Risk category string
    """
    if bmi_risk == 0:
        return "Normal"
    elif bmi_risk <= 0.075:
        return "Low"
    elif bmi_risk <= 0.175:
        return "Moderate"
    elif bmi_risk <= 0.30:
        return "High"
    else:
        return "Very High"
