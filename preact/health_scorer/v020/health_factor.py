from typing import Dict, Any, Optional
import logging


class HealthFactorScorer:
    """
    Redesigned Health Factor Scorer - v0.2.0
    
    Outputs H ∈ [0, 1] where:
    - 0 = worst observed health (no health assets)
    - 1 = best observed health (all optimal)
    
    Key changes from v0.1.0:
    - Removed arbitrary baseline of 10
    - All components normalized to [0, 1]
    - Asset accumulation model: H = Σ wᵢ · aᵢ
    - Weights sum to 1.0
    - Ratio-scale interpretation (H=0 meaningful, H=1 meaningful)
    
    Components:
    1. Socioeconomic Security (15%) - income + financial security
    2. Education (10%) - health literacy and access
    3. Physical Activity (20%) - exercise frequency and duration
    4. Sleep Quality (15%) - hours and quality
    5. Nutrition (15%) - balanced diet
    6. Immune System (10%) - vaccination status modulated by allergy burden
    7. Perceived Wellness (10%) - self-reported current health (independent of immune)
    8. Mental Health (5%) - conditions with deficit model
    """
    
    def __init__(
        self,
        question_map: Dict[str, int],
        question_options: Dict[str, Dict[str, Any]] = None,
        mental_health_lookup: Dict[int, list] = None
    ):
        self.question_map = question_map
        self.question_options = question_options or {}
        self.mental_health_lookup = mental_health_lookup or {}
    
    # --- Component weights (sum to 1.0) - Initial assumptions and possible area for future development ---
    W_SOCIOECONOMIC = 0.15
    W_EDUCATION = 0.10
    W_PHYSICAL_ACTIVITY = 0.20
    W_SLEEP = 0.15
    W_NUTRITION = 0.15
    W_IMMUNE = 0.10
    W_PERCEIVED = 0.10
    W_MENTAL = 0.05

    def _get_question_key(self, question_id: str) -> Optional[int]:
        """Get the numeric question_key for a given question_id."""
        return self.question_map.get(question_id)

    def _get_response(self, responses: Dict[int, Any], question_id: str, default: Any = None) -> Any:
        """Return the response for a logical question_id using the question_map."""
        q_key = self._get_question_key(question_id)
        if q_key is None:
            return default
        return responses.get(q_key, default)

    # --- Normalized asset component methods ---
    
    def _socioeconomic_asset(self, responses: Dict[int, Any]) -> float:
        """
        Socioeconomic security asset: a₁ ∈ [0, 1]
        
        Combines income status and financial security.
        
        Returns:
            0.0 = no income + great financial stress
            1.0 = active income + no financial concerns
        """
        income = self._get_response(responses, "income")
        finance = self._get_response(responses, "finance")
        
        # Parse income response
        income_value = 0.33  # Default: No income
        if income is not None:
            val = str(income).strip().lower()
            if "active" in val or val == "yes":
                income_value = 1.0
            elif "other" in val or "family" in val or "friend" in val:
                income_value = 0.67
            else:
                income_value = 0.33
        
        # Parse finance response
        finance_value = 0.5  # Neutral default when not answered
        if finance is not None:
            val = str(finance).strip().lower()
            if "no financial concerns" in val or "do not have any concerns" in val:
                finance_value = 1.0
            elif "some financial concerns" in val or "concern but does not add" in val:
                finance_value = 0.67
            elif "very concerned" in val or "great concern" in val or "causes additional stress" in val:
                finance_value = 0.33
        
        # Average of income and financial security
        a1 = (income_value + finance_value) / 2.0
        return a1
    
    def _education_asset(self, responses: Dict[int, Any]) -> float:
        """
        Education asset: a₂ ∈ [0, 1]
        
        6-tier education level mapping.
        
        Returns:
            0.0 = no formal education
            1.0 = PhD/professional degree
        """
        education = self._get_response(responses, "education")
        
        if education is None:
            return 0.5
        
        val_lower = str(education).strip().lower()
        
        if "phd" in val_lower or "professional degree" in val_lower:
            a2 = 1.0
        elif "master" in val_lower or "post-graduate" in val_lower or "postgraduate" in val_lower:
            a2 = 0.83
        elif "college" in val_lower or "university" in val_lower or "bachelor" in val_lower:
            a2 = 0.67
        elif "high school" in val_lower or "a level" in val_lower:
            a2 = 0.50
        elif "middle school" in val_lower or "secondary" in val_lower:
            a2 = 0.33
        elif "elementary" in val_lower or "primary" in val_lower:
            a2 = 0.17
        else:
            a2 = 0.0
        
        return a2
    
    def _physical_activity_asset(self, responses: Dict[int, Any]) -> float:
        """
        Physical activity asset: a₃ ∈ [0, 1]
        
        Based on exercise frequency and duration.
        WHO recommendation: 150-300 min/week = 2.5-5 hours
        
        Returns:
            0.0 = no exercise
            1.0 = ≥3.5 hours per week (exceeds WHO recommendation)
        """
        # DEBUG: Log what we're looking for and what we receive
        logger = logging.getLogger(__name__)
        logger.debug("DEBUG _physical_activity_asset:")
        logger.debug(f"  question_map sample: {dict(list(self.question_map.items())[:5])}")
        logger.debug(f"  responses keys: {list(responses.keys())}")
        logger.debug(f"  responses values sample: {dict(list(responses.items())[:5])}")
        
        q_exercise = self._get_question_key('exercise')
        q_days = self._get_question_key('exercisedayperweek')
        q_amount = self._get_question_key('exerciseamount')
        
        logger.debug(f"  'exercise' -> question_key: {q_exercise}")
        logger.debug(f"  'exercisedayperweek' -> question_key: {q_days}")
        logger.debug(f"  'exerciseamount' -> question_key: {q_amount}")
        
        # Check if the keys exist in responses
        logger.debug(f"  Key {q_exercise} in responses? {q_exercise in responses if q_exercise else 'N/A'}")
        logger.debug(f"  Key {q_days} in responses? {q_days in responses if q_days else 'N/A'}")
        logger.debug(f"  Key {q_amount} in responses? {q_amount in responses if q_amount else 'N/A'}")
        
        exercise_do = self._get_response(responses, "exercise")
        logger.debug(f"  exercise_do retrieved: {exercise_do}")
        
        if exercise_do is None or str(exercise_do).strip().lower() == "no":
            logger.debug(f"  Returning 0.0 (exercise_do is None or 'no')")
            return 0.0
        
        exercise_days = self._get_response(responses, "exercisedayperweek", 0)
        exercise_amount = self._get_response(responses, "exerciseamount")
        logger.debug(f"  exercise_days: {exercise_days}")
        logger.debug(f"  exercise_amount: {exercise_amount}")
        
        try:
            days = float(exercise_days) if exercise_days is not None else 0
        except (ValueError, TypeError):
            days = 0
        
        # Parse exercise amount to hours per session
        hours_per_session = 0.0
        if exercise_amount is not None:
            val = str(exercise_amount).strip()
            if val == "Less than 15 minutes":
                hours_per_session = 0.25
            elif val == "More than 2 hours per day":
                hours_per_session = 2.5
            else:
                try:
                    hours_per_session = float(val)
                except ValueError:
                    hours_per_session = 0.0
        
        weekly_hours = days * hours_per_session
        
        # Map weekly hours to [0, 1]
        if weekly_hours >= 3.5:
            a3 = 1.0
        elif weekly_hours >= 2.5:
            a3 = 0.83
        elif weekly_hours >= 1.5:
            a3 = 0.67
        elif weekly_hours >= 0.5:
            a3 = 0.50
        elif weekly_hours > 0:
            a3 = 0.33
        else:
            a3 = 0.17
        
        # Adjust for "Not currently"
        if str(exercise_do).strip().lower() == "not currently":
            a3 = a3 * 0.1  # 10% credit for past activity
        
        return a3
    
    def _sleep_asset(self, responses: Dict[int, Any]) -> float:
        """
        Sleep quality asset: a₄ ∈ [0, 1]
        
        Optimal sleep: 7-9 hours per night.
        
        Returns:
            0.0 = < 3 hours (severe sleep deprivation)
            1.0 = 8-9 hours (optimal range)
        """
        sleep_amount = self._get_response(responses, "sleepamount")
        
        if sleep_amount is None:
            return 0.5  # Default to moderate if not provided
        
        val = str(sleep_amount).strip()
        
        # Parse sleep amount to hours
        if val == "Less than 3 hours":
            hours = 1.5
        elif val == "More than 9 hours per day":
            hours = 9.5
        else:
            try:
                hours = float(val)
            except ValueError:
                hours = 6.0  # Default to moderate
        
        # Map to [0, 1] with optimal at 7-9 hours
        if 8.0 <= hours <= 9.0:
            a4 = 1.0
        elif 7.0 <= hours < 8.0:
            a4 = 0.95
        elif 6.0 <= hours < 7.0:
            a4 = 0.75
        elif 5.0 <= hours < 6.0:
            a4 = 0.50
        elif 3.0 <= hours < 5.0:
            a4 = 0.25
        else:
            a4 = 0.10
        
        return a4
    
    def _nutrition_asset(self, responses: Dict[int, Any]) -> float:
        """
        Nutrition quality asset: a₅ ∈ [0, 1]
        
        Based on balanced diet self-assessment.
        
        Returns:
            0.3 = no balanced diet (but some nutrition)
            1.0 = balanced diet
        """
        nutrition = self._get_response(responses, "balanceddiet")
        
        if nutrition is None:
            return 0.5  # Default to moderate
        
        val = str(nutrition).strip().lower()
        
        if val == "yes":
            a5 = 1.0
        elif val == "unsure":
            a5 = 0.6
        else:  # "No"
            a5 = 0.3  # Poor nutrition but non-zero floor
        
        return a5
    
    def _immune_asset(self, responses: Dict[int, Any]) -> float:
        """
        Immune system asset: a₆ ∈ [0, 1]
        
        Vaccination status boosts immune readiness; allergies indicate an immune
        system under additional burden (dysregulation). Perceived wellness is
        captured independently in a₇ to avoid double-counting.
        
        Returns:
            0.24 = not vaccinated + allergies present  (0.3 × 0.8)
            0.30 = not vaccinated, no allergies
            0.52 = unknown vaccination status + allergies (0.65 × 0.8)
            0.65 = unknown vaccination status, no allergies
            0.80 = vaccinated + allergies present
            1.00 = vaccinated, no allergies
        """
        vaccinations = self._get_response(responses, "vaccinations")
        allergies = self._get_response(responses, "allergies")
        
        # Parse vaccination status
        vaccination_base = 0.65  # Neutral default when not answered
        if vaccinations is not None:
            val = str(vaccinations).strip().lower()
            if val == "yes" or ("vaccinat" in val and "not" not in val):
                vaccination_base = 1.0
            elif "not vaccin" in val or val == "no":
                vaccination_base = 0.3
        
        # Allergy modifier: allergies indicate immune system dysregulation/burden
        allergy_modifier = 1.0  # Default: no penalty when not answered
        if allergies is not None:
            val = str(allergies).strip().lower()
            if val == "yes":
                allergy_modifier = 0.8  # 20% reduction for allergy burden
        
        a6 = vaccination_base * allergy_modifier
        return a6
    
    def _perceived_wellness_asset(self, responses: Dict[int, Any]) -> float:
        """
        Perceived wellness asset: a₇ ∈ [0, 1]
        
        Self-reported current health status (1-5 scale).
        Strong predictor of mortality and healthcare utilization.
        
        Returns:
            0.2 = poor health (rating 1)
            1.0 = excellent health (rating 5)
        """
        perceived_health = self._get_response(responses, "perceivedhealth", 3)
        
        try:
            rating = float(perceived_health)
            rating = max(1.0, min(5.0, rating))
        except (ValueError, TypeError):
            rating = 3.0
        
        a7 = rating / 5.0
        return a7
    
    def _mental_health_asset(self, responses: Dict[int, Any], sex: Optional[str]) -> float:
        """
        Mental health asset: a₈ ∈ [0, 1]
        
        Deficit model: starts at 1.0, reduced by condition burden.
        Uses prevalence × severity to avoid over-penalization.
        
        Returns:
            0.0 = severe mental health burden
            1.0 = no mental health conditions
        """
        mentalhealth = self._get_response(responses, "mentalhealth")
        
        if mentalhealth is None or str(mentalhealth).strip().lower() == "no":
            return 1.0  # No conditions = full asset
        
        mentalhealthcondition = self._get_response(responses, "mentalhealthcondition", [])
        
        # Parse conditions
        if isinstance(mentalhealthcondition, list):
            condition_items = mentalhealthcondition
        elif isinstance(mentalhealthcondition, str):
            # Try to parse as JSON array
            try:
                import json
                condition_items = json.loads(mentalhealthcondition.strip())
            except (json.JSONDecodeError, ValueError, TypeError):
                condition_items = [mentalhealthcondition]
        else:
            condition_items = [mentalhealthcondition] if mentalhealthcondition else []
        
        if not condition_items:
            return 1.0
        
        # Calculate burden from conditions
        total_burden = 0.0
        gender = str(sex).strip().lower() if sex else "unknown"
        if gender in ("female", "woman"):
            gender_key = "female"
        elif gender in ("male", "man"):
            gender_key = "male"
        else:
            gender_key = None  # intersex or not given: average the sexes' figures
        
        for condition in condition_items:
            # Parse condition to key
            if isinstance(condition, int):
                condition_key = condition
            else:
                try:
                    condition_key = int(condition)
                except (ValueError, TypeError):
                    # Try name lookup
                    condition_key = None
            
            if condition_key and condition_key in self.mental_health_lookup:
                lookup_list = self.mental_health_lookup[condition_key]
                
                # lookup_list is a list of dicts with gender-specific entries
                # Find the matching gender entry
                prevalence = 0.5
                severity = 0.5
                condition_name = f'key_{condition_key}'
                
                if isinstance(lookup_list, list):
                    entries = [e for e in lookup_list if isinstance(e, dict)]
                    # Exact match: "male" is a substring of "female", and the lookup
                    # lists Female first, so a substring test gave men women's figures.
                    matched = [e for e in entries
                               if str(e.get('gender', '')).strip().lower() == gender_key]
                    if gender_key is None:
                        matched = entries
                    if matched:
                        prevalence = sum(float(e.get('prevalence', 0.5)) for e in matched) / len(matched)
                        severity = sum(float(e.get('severity', 0.5)) for e in matched) / len(matched)
                        condition_name = matched[0].get('condition_name', f'key_{condition_key}')
                
                condition_burden = prevalence * severity
                total_burden += condition_burden
        
        # Apply burden as deficit (cap at 1.0)
        total_burden = min(1.0, total_burden)
        
        # Adjust for "Not currently" or "I have previously"
        status = str(mentalhealth).strip().lower()
        if "not currently" in status or "previously" in status:
            total_burden = total_burden * 0.25  # 25% residual impact
        
        a8 = max(0.0, 1.0 - total_burden)
        return a8
    
    # --- Main scoring method ---
    
    def score(self, survey_data: dict) -> tuple:
        """
        Compute normalized health index H ∈ [0, 1]
        
        Returns: (H, exercise_score, nutrition_score, exercise_data, h_components)
        
        exercise_data is a dict with:
          - do: "Yes" / "No" / "Not currently"
          - days: number of days per week (0-7)
          - amount: exercise amount per session
          
        h_components is a dict with all component values for latent factor tracking
        """
        health_responses = survey_data.get("health", {})
        sex = survey_data.get("sex_country", {}).get("sex")
        
        # Compute all normalized asset components
        a1 = self._socioeconomic_asset(health_responses)
        a2 = self._education_asset(health_responses)
        a3 = self._physical_activity_asset(health_responses)
        a4 = self._sleep_asset(health_responses)
        a5 = self._nutrition_asset(health_responses)
        a6 = self._immune_asset(health_responses)
        a7 = self._perceived_wellness_asset(health_responses)
        a8 = self._mental_health_asset(health_responses, sex)
        
        # Compute weighted health index
        H = (self.W_SOCIOECONOMIC * a1 +
             self.W_EDUCATION * a2 +
             self.W_PHYSICAL_ACTIVITY * a3 +
             self.W_SLEEP * a4 +
             self.W_NUTRITION * a5 +
             self.W_IMMUNE * a6 +
             self.W_PERCEIVED * a7 +
             self.W_MENTAL * a8)
        
        # Extract exercise data for BMI calculation
        exercise_data = {
            'do': self._get_response(health_responses, "exercise"),
            'days': self._get_response(health_responses, "exercisedayperweek", 0),
            'amount': self._get_response(health_responses, "exerciseamount")
        }
        
        # Return normalized values for v0.2.0 (risk_factor now handles both scales)
        # risk_factor.py will auto-detect based on value range
        exercise_score_normalized = a3
        nutrition_score_normalized = a5
        
        # Package components for latent factor tracking
        h_components = {
            'socioeconomic': a1,
            'education': a2,
            'physical_activity': a3,
            'sleep': a4,
            'nutrition': a5,
            'immune': a6,
            'perceived_wellness': a7,
            'mental_health': a8,
            'total': H
        }
        
        return (H, exercise_score_normalized, nutrition_score_normalized, exercise_data, h_components)
