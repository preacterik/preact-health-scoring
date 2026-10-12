from typing import Dict, Any, Optional

import logging

logger = logging.getLogger(__name__)

class HealthFactorScorer:
    """
    Scores health factor based on survey responses.
    
    Question structure (from actual survey):
    - income (q4): "Active income", "Income from other", "No income"
    - occupation (q5): list of 157 occupation options
    - education (q6): 6 education levels
    - finance (q7): 3 financial concern levels
    - balanceddiet (q34): "Yes", "No", "Unsure"
    - exercise (q36): "Yes", "No", "Not currently"
    - exercisedayperweek (q37): "0" to "7"
    - exerciseamount (q38): "Less than 15 minutes", "0.25", "0.5", "1", "2", "More than 2 hours per day"
    - sleepamount (q39): "Less than 3 hours", "3" through "9", "More than 9 hours per day"
    - immune system (q44): "Yes", "No"
    - mentalhealth (q40): "Yes", "No", "Not currently"
    - mentalhealthcondition (q41): list of condition keys
    """
    
    def __init__(
        self,
        question_map: Dict[str, int],  # Maps question_id to numeric question_key
        question_options: Dict[str, Dict[str, Any]] = None,
        mental_health_lookup: Dict[int, list] = None
    ):
        self.question_map = question_map
        self.question_options = question_options or {}
        self.mental_health_lookup = mental_health_lookup or {}

    def _get_question_key(self, question_id: str) -> Optional[int]:
        """Get the numeric question_key for a given question_id."""
        return self.question_map.get(question_id)

    def _get_response(self, responses: Dict[int, Any], question_id: str, default: Any = None) -> Any:
        """Return the coerced response for a logical question_id using the question_map."""
        q_key = self._get_question_key(question_id)
        if q_key is None:
            return default
        return responses.get(q_key, default)

    def score(self, survey_data: dict) -> tuple:
        """
        Compute health factor from survey_data["health"]. 
        
        Returns: (total_health, exercise_score, nutrition_score, exercise_data)
        
        exercise_data is a dict with:
          - do: "Yes" / "No" / "Not currently"
          - days: number of days per week (0-7)
          - amount: exercise amount per session
        """
        logger.debug(f"\n=== DEBUG: HealthFactorScorer.score ===")
        health_responses = survey_data.get("health", {})
        logger.debug(f"Health responses: {list(health_responses.keys())}")
        sex = survey_data.get("sex_country", {}).get("sex")
        logger.debug(f"Sex: {sex}")
        
        # Get condition keys from comorbidity scoring (if available)
        personal_condition_keys = survey_data.get('personal_condition_keys', [])
        logger.debug(f"Personal condition keys available: {personal_condition_keys}")
        
        # Initialize sub-scores
        income_score = self._income(health_responses)
        logger.debug(f"  Income score: {income_score}")
        
        education_score = self._education(health_responses)
        logger.debug(f"  Education score: {education_score}")
        
        nutrition_score = self._nutrition(health_responses)
        logger.debug(f"  Nutrition score: {nutrition_score}")
        
        exercise_score = self._exercise(health_responses)
        logger.debug(f"  Exercise score: {exercise_score}")
        
        # Extract exercise data for BMI muscular build detection
        exercise_data = {
            'do': self._get_response(health_responses, "exercise"),
            'days': self._get_response(health_responses, "exercisedayperweek", 0),
            'amount': self._get_response(health_responses, "exerciseamount")
        }
        
        sleep_score = self._sleep(health_responses)
        logger.debug(f"  Sleep score: {sleep_score}")
        
        immunesystem_score = self._immunesystem(health_responses, personal_condition_keys)
        logger.debug(f"  Immune system score: {immunesystem_score}")
        
        mental_health_score = self._mental_health(health_responses, sex)
        logger.debug(f"  Mental health score: {mental_health_score}")
        
        # Combine all scores
        total_health = (
            income_score + education_score + exercise_score + sleep_score + 
            nutrition_score + immunesystem_score + mental_health_score
        )
        logger.debug(f"Total Health Factor: {total_health}")
        return (total_health, exercise_score, nutrition_score, exercise_data)
    
    def _income(self, responses: Dict[int, Any]) -> float:
        """
        Score income and financial security (q4 + q7).
        
        Formula: 10 * (income_value/3) * (finance_value/3)
        
        Income options (q4):
          - "Active income" -> 3 (best)
          - "Income from other" -> 2 (middle)
          - "No income" -> 1 (worst)
        
        Finance options (q7):
          - "I have no financial concerns" -> 3 (best)
          - "I have some financial concerns" -> 2 (middle)
          - "Money is of great concern / causes stress" -> 1 (worst)
        
        Examples:
          - Active income + no concerns: 10 * (3/3) * (3/3) = 10.0
          - Active income + some concerns: 10 * (3/3) * (2/3) = 6.67
          - Active income + great concern: 10 * (3/3) * (1/3) = 3.33
          - No income + no concerns: 10 * (1/3) * (3/3) = 3.33
          - No income + great concern: 10 * (1/3) * (1/3) = 1.11
        """
        income = self._get_response(responses, "income")
        finance = self._get_response(responses, "finance")
        
        logger.debug(f"    _income: raw income = {income}, raw finance = {finance}")
        
        # Default to worst case if missing
        income_value = 1.0  # Default: No income
        finance_value = 3.0  # Default: No concerns if not provided
        
        # Parse income response
        if income is not None:
            val = str(income).strip().lower()
            if "active" in val or val == "yes":
                income_value = 3.0  # Best: Active income
                logger.debug(f"    _income: income='{val}' -> value=3.0 (active)")
            elif "other" in val or "family" in val or "friend" in val:
                income_value = 2.0  # Middle: Income from other sources
                logger.debug(f"    _income: income='{val}' -> value=2.0 (other)")
            else:
                income_value = 1.0  # Worst: No income
                logger.debug(f"    _income: income='{val}' -> value=1.0 (none)")
        else:
            logger.debug(f"    _income: income=None -> value=1.0 (default worst)")
        
        # Parse finance response with exact string matching
        if finance is not None:
            val = str(finance).strip().lower()
            
            # Check for exact matches first (case-insensitive)
            if "no financial concerns" in val or "do not have any concerns about money" in val:
                finance_value = 3.0  # Best: No concerns
                logger.debug(f"    _finance: finance='{val}' -> value=3.0 (no concerns)")
            elif "some financial concerns" in val or "money is a concern but does not add to my stress" in val:
                finance_value = 2.0  # Middle: Some concerns but no stress
                logger.debug(f"    _finance: finance='{val}' -> value=2.0 (some concerns)")
            elif "very concerned about my finances" in val or "money is of great concern to me and causes additional stress" in val or "great concern" in val:
                finance_value = 1.0  # Worst: Very concerned, causes stress
                logger.debug(f"    _finance: finance='{val}' -> value=1.0 (great concern/stress)")
            else:
                # If string doesn't match known patterns, log warning and default to middle
                finance_value = 2.0
                logger.warning(f"    _finance: WARNING - finance='{val}' -> no exact match, defaulting to 2.0")
        else:
            logger.debug(f"    _finance: finance=None -> value=3.0 (not provided, assume no concerns)")
        
        # Calculate final score: 10 * (income/3) * (finance/3)
        score = 10.0 * (income_value / 3.0) * (finance_value / 3.0)
        
        logger.debug(f"    _income: final calculation: 10 * {income_value}/3 * {finance_value}/3 = {score:.2f}")
        return score

    def _education(self, responses: Dict[int, Any]) -> float:
        """
        Score education level (q6).
        Maps 6 education levels to 1/6 through 6/6 fractions.
        """
        education = self._get_response(responses, "education")
        logger.debug(f"    _education: raw value = {education}")
        if education is None:
            logger.debug(f"    _education: returning 0.0 (None)")
            return 0.0

        val = str(education).strip()
        
        # Case-insensitive lookup for education levels
        val_lower = val.lower()
        
        if "phd" in val_lower or "professional degree" in val_lower:
            fraction = 6.0 / 6.0
        elif "master" in val_lower or "post-graduate" in val_lower or "postgraduate" in val_lower:
            fraction = 5.0 / 6.0
        elif "college" in val_lower or "university" in val_lower or "bachelor" in val_lower:
            fraction = 4.0 / 6.0
        elif "high school" in val_lower or "a level" in val_lower:
            fraction = 3.0 / 6.0
        elif "middle school" in val_lower or "secondary" in val_lower:
            fraction = 2.0 / 6.0
        elif "elementary" in val_lower or "primary" in val_lower:
            fraction = 1.0 / 6.0
        else:
            fraction = 0.0  # Unknown education level
        
        score = 10.0 * fraction
        logger.debug(f"    _education: '{val}' -> fraction={fraction}, score={score}")
        return score

    def _exercise(self, responses: Dict[int, Any]) -> float:
        """
        Score exercise using three questions (q36, q37, q38):
        - exercise (q36): "Yes" / "Not currently" / "No"
        - exercisedayperweek (q37): 0-7
        - exerciseamount (q38): text like "Less than 15 minutes", "0.25", "1", "2", "More than 2 hours per day"
        
        Returns 0-10 score. If "Not currently", scales result by 0.1.
        """
        exercise_do = self._get_response(responses, "exercise")
        logger.debug(f"    _exercise: raw value = {exercise_do}")
        if exercise_do is None:
            logger.debug(f"    _exercise: returning 0.0 (None)")
            return 0.0

        do_val = str(exercise_do).strip().lower()
        
        # No exercise
        if do_val == "no":
            logger.debug(f"    _exercise: 'no' -> 0.0")
            return 0.0
        
        # Not currently exercising
        if do_val == "not currently":
            # Compute score from frequency/amount, but scale by 0.1
            score = self._compute_weekly_exercise_hours(responses)
            final_score = score * 0.1
            logger.debug(f"    _exercise: 'not currently' -> base={score}, scaled={final_score}")
            return final_score
        
        # Yes, exercising
        if do_val == "yes":
            score = self._compute_weekly_exercise_hours(responses)
            logger.debug(f"    _exercise: 'yes' -> {score}")
            return score
        
        logger.debug(f"    _exercise: unknown '{do_val}' -> 0.0")
        return 0.0

    def _compute_weekly_exercise_hours(self, responses: Dict[int, Any]) -> float:
        """Helper to compute weekly exercise hours and map to 6-tier scale."""
        exercise_days = self._get_response(responses, "exercisedayperweek", 0)
        exercise_amount = self._get_response(responses, "exerciseamount")
        logger.debug(f"      exercise_days={exercise_days}, exercise_amount={exercise_amount}")
        
        try:
            days = float(exercise_days) if exercise_days is not None else 0
        except (ValueError, TypeError):
            days = 0
        
        # Parse exercise_amount text to hours per session
        hours_per_session = self._parse_exercise_amount(exercise_amount)
        
        # Compute weekly hours
        weekly_hours = days * hours_per_session
        logger.debug(f"      weekly_hours={weekly_hours} (days={days} * hours_per_session={hours_per_session})")
        
        # Map to 6-tier scale
        if weekly_hours >= 3.5:
            return 10.0 * (6.0 / 6.0)
        elif weekly_hours >= 2.5:
            return 10.0 * (5.0 / 6.0)
        elif weekly_hours >= 1.5:
            return 10.0 * (4.0 / 6.0)
        elif weekly_hours >= 0.5:
            return 10.0 * (3.0 / 6.0)
        elif weekly_hours > 0:
            return 10.0 * (2.0 / 6.0)
        else:
            return 10.0 * (1.0 / 6.0)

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

    def _sleep(self, responses: Dict[int, Any]) -> float:
        """
        Score sleep quality and duration using sleepamount (q39).
        Options: "Less than 3 hours", "3" through "9", "More than 9 hours per day"
        
        Returns 0-10 score based on hours per night.
        """
        sleep_amount = self._get_response(responses, "sleepamount")
        logger.debug(f"    _sleep: raw value = {sleep_amount}")
        if sleep_amount is None:
            logger.debug(f"    _sleep: returning 0.0 (None)")
            return 0.0
        
        hours_per_night = self._parse_sleep_amount(sleep_amount)
        logger.debug(f"    _sleep: parsed hours = {hours_per_night}")
        
        # Map to 6-tier scale based on sleep hours
        # Optimal is 7-8 hours
        if hours_per_night >= 8:
            return 10.0 * (6.0 / 6.0)
        elif hours_per_night >= 7:
            return 10.0 * (5.0 / 6.0)
        elif hours_per_night >= 6:
            return 10.0 * (4.0 / 6.0)
        elif hours_per_night >= 5:
            return 10.0 * (3.0 / 6.0)
        elif hours_per_night >= 3:
            return 10.0 * (2.0 / 6.0)
        else:
            return 10.0 * (1.0 / 6.0)

    def _parse_sleep_amount(self, sleep_amount: Any) -> float:
        """
        Parse sleepamount (q39) to hours per night.
        Options: "Less than 3 hours", "3", "4", "5", "6", "7", "8", "9", "More than 9 hours per day"
        """
        if sleep_amount is None:
            return 0.0
        
        val = str(sleep_amount).strip()
        
        # Special cases
        if val == "Less than 3 hours":
            return 1.5
        elif val == "More than 9 hours per day":
            return 9.5
        
        # Try direct numeric parsing
        try:
            return float(val)
        except ValueError:
            return 0.0

    def _nutrition(self, responses: Dict[int, Any]) -> float:
        """
        Score nutrition quality (q34: balanceddiet).
        Options: "Yes" -> 10.0, "Unsure" -> 7.5, "No" -> 5.0
        Even with no balanced diet, there is still some nutrition intake.
        """
        nutrition = self._get_response(responses, "balanceddiet")
        logger.debug(f"    _nutrition: raw value = {nutrition}")
        if nutrition is None:
            logger.debug(f"    _nutrition: returning 5.0 (default - some nutrition)")
            return 5.0

        val = str(nutrition).strip().lower()
        
        if val == "yes":
            score = 10.0
            logger.debug(f"    _nutrition: '{val}' -> {score}")
            return score
        elif val == "unsure":
            score = 7.5  # Moderate credit for uncertainty
            logger.debug(f"    _nutrition: '{val}' -> {score}")
            return score
        else:  # "No"
            score = 5.0  # Poor nutrition
            logger.debug(f"    _nutrition: '{val}' -> {score}")
            return score

    def _immunesystem(self, responses: Dict[int, Any], condition_keys: list = None) -> float:
        """
        Score vaccination status (q44) with adjustment for allergies and immune conditions.
        
        Logic:
        - Not vaccinating ("No") without immune concerns -> base score 3
        - Not vaccinating ("No") with immune concerns -> base score 1
        - Vaccinating ("Yes") without immune concerns -> base score 10
        - Vaccinating ("Yes") with immune concerns -> base score 7.5
        
        Perceived health (q42): 1-5 scale multiplier
        
        Immune-related condition keys to check: 
        - Allergies, autoimmune diseases, immunodeficiency, etc.
        """
        vaccinations = self._get_response(responses, "vaccinations")
        allergies = self._get_response(responses, "allergies")  # Check if there's an allergy question
        
        logger.debug(f"    _immunesystem: vaccinations={vaccinations}, allergies={allergies}")
        logger.debug(f"    _immunesystem: condition_keys={condition_keys}")
        
        if vaccinations is None:
            logger.debug(f"    _immunesystem: returning 0.0 (None)")
            return 0.0

        val = str(vaccinations).strip().lower()
        
        # Base score from vaccination status
        # Check for "not vaccinating" or "no" patterns
        if "not vaccin" in val or "not vaccin" in val or val == "no":
            base_score = 3.0
            is_vaccinating = False
            logger.debug(f"    _immunesystem: '{val}' (not vaccinating) -> base_score=3.0")
        # Check for "yes" or "vaccinating" (without "not") patterns
        elif val == "yes" or ("vaccinat" in val and "not" not in val):
            base_score = 10.0
            is_vaccinating = True
            logger.debug(f"    _immunesystem: '{val}' (vaccinating) -> base_score=10.0")
        else:
            base_score = 0.0
            is_vaccinating = False
            logger.debug(f"    _immunesystem: '{val}' (unknown) -> base_score=0.0")
        
        # Check for allergies or immune-related conditions
        has_immune_concern = False
        
        # Check allergies question
        if allergies is not None:
            allergy_val = str(allergies).strip().lower()
            if allergy_val == "yes" or allergy_val == "true":
                has_immune_concern = True
                logger.debug(f"    _immunesystem: has allergies -> immune_concern=True")
        
        # Check for immune-related comorbidity conditions
        # Common immune-related condition keys (these may vary by your lookup table)
        immune_condition_keys = [
            # Add specific keys from your dim_comorbidity table that relate to immune issues
            # Examples: HIV/AIDS, Immunodeficiency, Autoimmune diseases, etc.
            # You'll need to verify the actual keys in your database
        ]
        
        if condition_keys:
            for key in condition_keys:
                if key in immune_condition_keys:
                    has_immune_concern = True
                    logger.debug(f"    _immunesystem: has immune-related condition (key={key}) -> immune_concern=True")
                    break
        
        # Adjust base score if immune concerns present
        if has_immune_concern:
            if is_vaccinating:
                base_score = 7.5
                logger.debug(f"    _immunesystem: vaccinating WITH immune concerns -> adjusted base_score=7.5")
            else:
                base_score = 1.0
                logger.debug(f"    _immunesystem: NOT vaccinating WITH immune concerns -> adjusted base_score=1.0")
        
        # Get perceived health rating (q42): range 1-5
        perceived_health = self._get_response(responses, "perceivedhealth", 1)
        logger.debug(f"    _immunesystem: perceived_health (raw) = {perceived_health}")
        
        try:
            perceived_health_value = float(perceived_health)
        except (ValueError, TypeError) as e:
            logger.debug(f"    _immunesystem: failed to convert perceived_health to float: {e}, using 1.0")
            perceived_health_value = 1.0
        
        # Clamp to valid range 1-5
        perceived_health_value = max(1.0, min(5.0, perceived_health_value))
        logger.debug(f"    _immunesystem: perceived_health_value (clamped) = {perceived_health_value}")
        
        # Apply perceived health multiplier
        final_score = base_score * (perceived_health_value / 5.0)
        logger.debug(f"    _immunesystem: final_score = {base_score} * ({perceived_health_value}/5) = {final_score:.2f}")
        
        return final_score

    def _mental_health(self, responses: Dict[int, Any], sex: Optional[str]) -> float:
        """
        Score mental health conditions using lookup table (q40: mentalhealth, q41: mentalhealthcondition).
        Also incorporates perceived health (q42: perceivedhealth) in final score.
        
        Note: mentalhealthcondition keys are condition_key values from dim_health_conditions
        where condition_category = 'mental_health'. The lookup table uses mentalhealthcondition_key
        as column name but it references dim_health_conditions(condition_key) via FK constraint.
        
        Formula: (10 - 10*(prevalence * severity)) * (perceivedhealth / 5)
        
        First checks q40 (mentalhealth): "Yes" / "I have previously" / "No"
        - If "Yes", full scoring applies
        - If "I have previously" or "Not currently", score is reduced by 0.25 (1/4 impact)
        - If "No", returns 0
        
        Uses q42 (perceivedhealth) rating from 1-5 as final multiplier.
        
        Returns score based on gender-specific prevalence and severity from lookup table.
        """
        mentalhealth = self._get_response(responses, "mentalhealth")
        logger.debug(f"    _mental_health: raw mentalhealth = {mentalhealth}, sex = {sex}")
        if not self.mental_health_lookup:
            logger.debug(f"    _mental_health: No lookup table, returning 0.0")
            return 0.0
        
        if mentalhealth is None:
            logger.debug(f"    _mental_health: mentalhealth is None, returning 0.0")
            return 0.0
        
        mentalhealth_val = str(mentalhealth).strip().lower()
        logger.debug(f"    _mental_health: mentalhealth_val after lower() = '{mentalhealth_val}'")

        # Determine if we should score mental health and what multiplier to use
        score_multiplier = 1.0
        if mentalhealth_val == "yes":
            score_multiplier = 1.0
            logger.debug(f"    _mental_health: 'yes' - full impact (multiplier=1.0)")
        elif mentalhealth_val in ["i have previously", "not currently"]:
            score_multiplier = 0.75
            logger.debug(f"    _mental_health: '{mentalhealth_val}' - reduced impact (multiplier=0.75)")
        elif mentalhealth_val == "no":
            # No mental health conditions = sum will be 0, formula becomes 10 * (perceived_health/5)
            logger.debug(f"    _mental_health: '{mentalhealth_val}' - no conditions, will use empty condition list")
            score_multiplier = 1.0
        else:
            logger.debug(f"    _mental_health: '{mentalhealth_val}' - unknown value, returning 0.0")
            return 0.0
        
        if sex is None:
            logger.debug(f"    _mental_health: sex is None, returning 0.0")
            return 0.0
        
        gender = str(sex).strip().title()  # "Male" or "Female" or "Intersex"
        logger.debug(f"    _mental_health: gender = '{gender}'")
        
        # Get condition key(s) from q41
        # Note: Array responses are already parsed by utils._coerce_value()
        condition_response = self._get_response(responses, "mentalhealthcondition")
        logger.debug(f"    _mental_health: condition_response (raw) = {condition_response}, type = {type(condition_response)}")
        
        # If "No" to mental health, use empty list so sum = 0
        if mentalhealth_val == "no":
            condition_keys = []
            logger.debug(f"    _mental_health: 'no' mental health conditions, using empty list")
        elif condition_response is None:
            logger.debug(f"    _mental_health: condition_response is None, returning 0.0")
            return 0.0
        else:
            # condition_response should already be coerced by utils._coerce_value()
            # It will be a list if it was a JSON array, or a single value otherwise
            if isinstance(condition_response, list):
                condition_keys = condition_response
                logger.debug(f"    _mental_health: condition_response is a list: {condition_keys}")
            elif isinstance(condition_response, str):
                # Fallback: try to parse as JSON array if it wasn't coerced upstream
                condition_str = condition_response.strip()
                if condition_str.startswith('[') and condition_str.endswith(']'):
                    try:
                        import json
                        condition_keys = json.loads(condition_str)
                        logger.debug(f"    _mental_health: fallback parsed JSON string to list: {condition_keys}")
                    except json.JSONDecodeError as e:
                        # Try to convert single string value to int
                        try:
                            condition_keys = [int(condition_str)]
                            logger.debug(f"    _mental_health: converted string to single-item list: {condition_keys}")
                        except (ValueError, TypeError) as e2:
                            logger.debug(f"    _mental_health: failed to parse '{condition_response}': {e}, {e2}, returning 0.0")
                            return 0.0
                else:
                    # Single string numeric value
                    try:
                        condition_keys = [int(condition_str)]
                        logger.debug(f"    _mental_health: converted string to single-item list: {condition_keys}")
                    except (ValueError, TypeError) as e:
                        logger.debug(f"    _mental_health: failed to convert '{condition_response}' to int: {e}, returning 0.0")
                        return 0.0
            else:
                # Single numeric value
                try:
                    condition_keys = [int(condition_response)]
                    logger.debug(f"    _mental_health: converted to single-item list: {condition_keys}")
                except (ValueError, TypeError) as e:
                    logger.debug(f"    _mental_health: failed to convert '{condition_response}' to int: {e}, returning 0.0")
                    return 0.0
        
        # Calculate total prevalence * severity
        # Group related conditions to avoid double-counting (e.g., Depression + Postnatal Depression)
        # Use condition_category from dim_health_conditions for grouping
        # Categories with prevalence mapping: 'Anxiety disorders', 'Depression', 'Bipolar disorder', 'Eating disorders', 'Schizophrenia'
        # Category without prevalence mapping: 'mental_health_other'
        condition_families = {
            'Anxiety disorders': ['anxiety disorders', 'anxiety', 'panic', 'phobia'],
            'Depression': ['depression', 'depressive', 'dysthymia', 'seasonal affective'],
            'Bipolar disorder': ['bipolar disorder', 'bipolar', 'manic', 'hypomania', 'cyclothymic'],
            'Eating disorders': ['eating disorders', 'eating', 'anorexia', 'bulimia', 'binge eating', 'arfid'],
            'Schizophrenia': ['schizophrenia', 'psychotic', 'psychosis', 'schizoaffective', 'delusional', 'catatonia'],
        }
        
        # Track which family each condition belongs to
        family_conditions = {}  # {family_name: [(condition_key, prevalence, severity, category), ...]}
        ungrouped_conditions = []  # Conditions that don't fit a family OR are 'mental_health_other' (no prevalence scoring)
        
        total_prevalence_severity = 0.0
        logger.debug(f"    _mental_health: processing {len(condition_keys)} condition key(s)")
        
        for idx, condition_key in enumerate(condition_keys):
            logger.debug(f"      condition #{idx+1}: key = {condition_key}")
            try:
                condition_key = int(condition_key)
            except (ValueError, TypeError) as e:
                logger.debug(f"      condition #{idx+1}: failed to convert to int: {e}, skipping")
                continue
            
            # Look up prevalence and severity for this condition + gender
            condition_data = self.mental_health_lookup.get(condition_key, [])
            logger.debug(f"      condition #{idx+1}: lookup returned {len(condition_data)} entries")
            
            # Debug: Show the condition name from lookup
            if condition_data:
                condition_name = condition_data[0].get("condition_name", "Unknown")
                logger.debug(f"      🔍 DEBUG: condition_key={condition_key} → condition_name='{condition_name}'")
            else:
                logger.warning(f"      ⚠️  DEBUG: condition_key={condition_key} → NOT FOUND in lookup table")
            
            found_match = False
            for entry in condition_data:
                entry_gender = entry.get("gender")
                condition_name = entry.get("condition_name", "Unknown")
                condition_category = entry.get("condition_category", "").lower()
                logger.debug(f"        checking entry: name='{condition_name}', gender='{entry_gender}', category='{condition_category}' (looking for '{gender}')")
                if entry_gender == gender:
                    prevalence = float(entry.get("prevalence", 0))
                    severity = float(entry.get("severity", 0))
                    
                    # Determine which family this condition belongs to based on category
                    assigned_family = None
                    for family_name, keywords in condition_families.items():
                        if any(keyword in condition_category for keyword in keywords):
                            assigned_family = family_name
                            break
                    
                    if assigned_family:
                        if assigned_family not in family_conditions:
                            family_conditions[assigned_family] = []
                        family_conditions[assigned_family].append((condition_key, prevalence, severity, condition_category))
                        logger.debug(f"        ✅ MATCH! '{condition_name}' → prevalence={prevalence}, severity={severity}, family='{assigned_family}'")
                    else:
                        ungrouped_conditions.append((condition_key, prevalence, severity, condition_category))
                        logger.debug(f"        ✅ MATCH! '{condition_name}' → prevalence={prevalence}, severity={severity}, ungrouped")
                    
                    found_match = True
                    break  # Use first gender match
            
            if not found_match:
                logger.debug(f"      condition #{idx+1}: no gender match found")
        
        # Score each family (take max prevalence*severity, optionally multiply if multiple conditions)
        for family_name, conditions in family_conditions.items():
            if len(conditions) == 1:
                _, prevalence, severity, category = conditions[0]
                contribution = prevalence * severity
                logger.debug(f"      Family '{family_name}': 1 condition ('{category}'), contribution={contribution}")
                total_prevalence_severity += contribution
            else:
                # Multiple related conditions - use max, optionally multiply by complexity factor
                max_contribution = max(prev * sev for _, prev, sev, _ in conditions)
                complexity_multiplier = 1.0 + (0.1 * (len(conditions) - 1))  # +10% per additional related condition
                complexity_multiplier = min(complexity_multiplier, 1.5)  # Cap at 1.5x
                contribution = max_contribution * complexity_multiplier
                condition_categories = [cat for _, _, _, cat in conditions]
                logger.debug(f"      Family '{family_name}': {len(conditions)} conditions {condition_categories}")
                logger.debug(f"        max_contribution={max_contribution}, complexity_multiplier={complexity_multiplier:.2f}, final={contribution}")
                total_prevalence_severity += contribution
        
        # Score ungrouped conditions normally
        for condition_key, prevalence, severity, category in ungrouped_conditions:
            contribution = prevalence * severity
            logger.debug(f"      Ungrouped condition '{category}': contribution={contribution}")
            total_prevalence_severity += contribution
        
        logger.debug(f"    _mental_health: total_prevalence_severity = {total_prevalence_severity}")
        
        # Get perceived health rating (q42): range 1-5
        perceived_health = self._get_response(responses, "perceivedhealth", 1)
        logger.debug(f"    _mental_health: perceived_health (raw) = {perceived_health}")
        
        try:
            perceived_health_value = float(perceived_health)
        except (ValueError, TypeError) as e:
            logger.debug(f"    _mental_health: failed to convert perceived_health to float: {e}, using 1.0")
            perceived_health_value = 1.0
        
        # Clamp to valid range 1-5
        perceived_health_value = max(1.0, min(5.0, perceived_health_value))
        logger.debug(f"    _mental_health: perceived_health_value (clamped) = {perceived_health_value}")
        
        # Formula breakdown:
        # 1. Sum all (prevalence * severity) → total_prevalence_severity
        # 2. Multiply by 10 → total_prevalence_severity * 10
        # 3. Subtract from 10 → 10 - (total_prevalence_severity * 10)
        # 4. Multiply by perceived_health/5
        # 5. Apply score_multiplier
        
        step1 = total_prevalence_severity
        step2 = step1 * 10.0
        step3 = 10.0 - step2
        step4 = step3 * (perceived_health_value / 5.0)
        base_score = step4
        mental_health_score = base_score * score_multiplier
        
        logger.debug(f"    _mental_health: step1 (sum of prev*sev) = {step1}")
        logger.debug(f"    _mental_health: step2 (sum * 10) = {step2}")
        logger.debug(f"    _mental_health: step3 (10 - step2) = {step3}")
        logger.debug(f"    _mental_health: step4 (step3 * perceived/5) = {step4}")
        logger.debug(f"    _mental_health: base_score = {base_score}")
        logger.debug(f"    _mental_health: final score = {mental_health_score} (base * {score_multiplier})")
        return mental_health_score