import numpy as np
from datetime import datetime
from dateutil import relativedelta
from re import match

from typing import Dict, Any, Optional
from ..utils import _coerce_value

import logging

logger = logging.getLogger(__name__)

class RiskFactorScorer:
    """
    Scores risk factor based on survey responses and risk lookup.
    Uses numeric question_key indexing and new db/utils structure.
    """

    def __init__(
        self,
        question_map: Dict[str, int],  # Maps question_id to numeric question_key
        question_options: Dict[str, Dict[str, Any]] = None,
        risk_lookup: Optional[Dict[str, dict]] = None,
        condition_metadata: Dict[int, Dict[str, Any]] = None
    ):
        self.question_map = question_map
        self.question_options = question_options or {}
        self.risk_lookup = risk_lookup or {}  # Now dict indexed by risk_id
        self.condition_metadata = condition_metadata or {}

    # --- Helper methods for question mapping and response ---
    def _get_question_key(self, question_id: str) -> Optional[int]:
        """Get the numeric question_key for a given question_id."""
        return self.question_map.get(question_id)

    def _get_response(self, responses: Dict[int, Any], question_id: str, default: Any = None) -> Any:
        """Return the coerced response for a logical question_id using the question_map."""
        q_key = self._get_question_key(question_id)
        if q_key is None:
            return default
        return responses.get(q_key, default)

    # --- Risk scoring methods for each domain ---
    def _alcohol_risk(self, responses: dict, sex: str = None):
        """
        Score alcohol risk with gender-based NIAAA heavy drinking thresholds.
        Returns tuple: (drinks_per_week, risk_multiplier)
        
        Thresholds:
        - Female: >= 8 drinks/week = 1.0, >= 6 = 0.75, >= 4 = 0.5, >= 2 = 0.25
        - Male: >= 15 drinks/week = 1.0, >= 11.25 = 0.75, >= 7.5 = 0.5, >= 3.75 = 0.25
        """
        q_current = "alcohol"
        q_freq = "alcoholdayperweek"
        q_amount = "alcoholamount"
        q_last = "alcohollastdate"

        opts_current = self.question_options.get(q_current, {}).get("accepted_responses", [])
        opts_freq = self.question_options.get(q_freq, {}).get("accepted_responses", [])
        opts_amount = self.question_options.get(q_amount, {}).get("accepted_responses", [])

        resp_current = self._get_response(responses, q_current, default=None)
        resp_freq = self._get_response(responses, q_freq, default=None)
        resp_amount = self._get_response(responses, q_amount, default=None)
        resp_last = self._get_response(responses, q_last, default=None)
        
        logger.debug(f"    _alcohol_risk: current={resp_current}, freq={resp_freq}, amount={resp_amount}, last={resp_last}")

        resp_current = resp_current  # Yes/No/Not currently, already string
        freq_days = _coerce_value(resp_freq, data_type="numeric", default_numeric=0, accepted_options=opts_freq)
        amount = _coerce_value(resp_amount, data_type="numeric", default_numeric=0, accepted_options=opts_amount)
        
        logger.debug(f"    _alcohol_risk: resp_freq type={type(resp_freq)}, isinstance check={isinstance(resp_freq, (int, float))}, freq_days={freq_days}")
        logger.debug(f"    _alcohol_risk: resp_amount type={type(resp_amount)}, amount={amount}")

        if resp_current == "No":
            logger.debug(f"    _alcohol_risk: 'No' -> (0.0, 1.0)")
            return (0.0, 1.0)
        
        # Calculate drinks per week
        drinks_per_week = freq_days * amount
        
        # Determine heavy drinking threshold and calculate multiplier
        gender = str(sex).strip().lower() if sex else "unknown"
        if "female" in gender or "woman" in gender:
            heavy_threshold = 8.0
        elif "male" in gender or "man" in gender:
            heavy_threshold = 15.0
        else:
            # Default to more conservative female threshold
            heavy_threshold = 8.0
            logger.debug(f"    _alcohol_risk: unknown gender '{sex}', using female threshold")
        
        # Calculate multiplier based on percentage of heavy drinking threshold
        if drinks_per_week >= heavy_threshold:
            multiplier = 1.0
        elif drinks_per_week >= heavy_threshold * 0.75:
            multiplier = 0.75
        elif drinks_per_week >= heavy_threshold * 0.5:
            multiplier = 0.5
        elif drinks_per_week >= heavy_threshold * 0.25:
            multiplier = 0.25
        else:
            multiplier = 0.0  # Below 25% threshold, no risk
        
        if resp_current == "Yes":
            logger.debug(f"    _alcohol_risk: 'Yes' -> drinks/week={drinks_per_week}, threshold={heavy_threshold}, multiplier={multiplier}")
            return (drinks_per_week, multiplier)
        if resp_current == "Not currently":
            months_since_last = None
            if resp_last:
                try:
                    dt = datetime.strptime(resp_last, "%Y-%m-%d")
                    now = datetime.now()
                    delta = relativedelta.relativedelta(now, dt)
                    months_since_last = delta.years * 12 + delta.months
                except Exception:
                    months_since_last = None
            if months_since_last and months_since_last > 0:
                # Adjust multiplier for time since last use
                adjusted_multiplier = multiplier / months_since_last
                logger.debug(f"    _alcohol_risk: 'Not currently' -> drinks/week={drinks_per_week}, months_since={months_since_last}, multiplier={adjusted_multiplier}")
                return (drinks_per_week, adjusted_multiplier)
            else:
                logger.debug(f"    _alcohol_risk: 'Not currently' but no valid months_since -> (0.0, 1.0)")
                return (0.0, 1.0)
        logger.debug(f"    _alcohol_risk: unknown state '{resp_current}' -> (0.0, 1.0)")
        return (0.0, 1.0)

    def _smoking_risk(self, responses: dict):
      """
      Score smoking risk: If 'No', return 0. If 'Yes', risk = days per week * packs per day. If 'Not currently', risk = (days per week * packs per day) / months since last use.
      """
      q_current = "smoke"
      q_freq = "smokedayperweek"
      q_amount = "smokeamount"
      q_last = "smokelastdate"

      opts_current = self.question_options.get(q_current, {}).get("accepted_responses", [])
      opts_freq = self.question_options.get(q_freq, {}).get("accepted_responses", [])
      opts_amount = self.question_options.get(q_amount, {}).get("accepted_responses", [])

      resp_current = self._get_response(responses, q_current, default=None)
      resp_freq = self._get_response(responses, q_freq, default=None)
      resp_amount = self._get_response(responses, q_amount, default=None)
      resp_last = self._get_response(responses, q_last, default=None)
      
      logger.debug(f"    _smoking_risk: current={resp_current}, freq={resp_freq}, amount={resp_amount}, last={resp_last}")

      resp_current = resp_current
      freq_days = _coerce_value(resp_freq, data_type="numeric", default_numeric=0, accepted_options=opts_freq)
      amount = _coerce_value(resp_amount, data_type="numeric", default_numeric=0, accepted_options=opts_amount)

      if resp_current == "No":
        return 0.0
      if resp_current == "Yes":
        return freq_days * amount
      if resp_current == "Not currently":
        months_since_last = None
        if resp_last:
          try:
            dt = datetime.strptime(resp_last, "%Y-%m-%d")
            now = datetime.now()
            delta = relativedelta.relativedelta(now, dt)
            months_since_last = delta.years * 12 + delta.months
          except Exception:
            months_since_last = None
        if months_since_last and months_since_last > 0:
          return (freq_days * amount) / months_since_last
        else:
          return 0.0
      return 0.0

    def _drug_risk(self, responses: dict):
      """
      Score drug risk: If 'No', return 0. If 'Yes', risk = days per week * times per day. If 'Not currently', risk = (days per week * times per day) / months since last use.
      """
      q_current = "recdrugs"
      q_freq = "drugfrequency"
      q_amount = "drugamount"
      q_last = "druglastdate"

      opts_current = self.question_options.get(q_current, {}).get("accepted_responses", [])
      opts_freq = self.question_options.get(q_freq, {}).get("accepted_responses", [])
      opts_amount = self.question_options.get(q_amount, {}).get("accepted_responses", [])

      resp_current = self._get_response(responses, q_current, default=None)
      resp_freq = self._get_response(responses, q_freq, default=None)
      resp_amount = self._get_response(responses, q_amount, default=None)
      resp_last = self._get_response(responses, q_last, default=None)
      
      logger.debug(f"    _drug_risk: current={resp_current}, freq={resp_freq}, amount={resp_amount}, last={resp_last}")

      resp_current = resp_current
      freq_days = _coerce_value(resp_freq, data_type="numeric", default_numeric=0, accepted_options=opts_freq)
      amount = _coerce_value(resp_amount, data_type="numeric", default_numeric=0, accepted_options=opts_amount)
      
      logger.debug(f"    _drug_risk: freq_days={freq_days}, amount={amount}")

      if resp_current == "No":
        logger.debug(f"    _drug_risk: 'No' -> returning 0.0")
        return 0.0
      if resp_current == "Yes":
        # If user says Yes but doesn't provide amount, assume amount=1 (minimal use per occasion)
        if amount == 0 and freq_days > 0:
          amount = 1.0
          logger.debug(f"    _drug_risk: amount was 0 but freq>0, defaulting amount to 1.0")
        risk_score = freq_days * amount
        logger.debug(f"    _drug_risk: 'Yes' -> freq_days={freq_days} * amount={amount} = {risk_score}")
        return risk_score
      if resp_current == "Not currently":
        months_since_last = None
        if resp_last:
          try:
            dt = datetime.strptime(resp_last, "%Y-%m-%d")
            now = datetime.now()
            delta = relativedelta.relativedelta(now, dt)
            months_since_last = delta.years * 12 + delta.months
          except Exception:
            months_since_last = None
        if months_since_last and months_since_last > 0:
          # If user says Not currently but doesn't provide amount, assume amount=1
          if amount == 0 and freq_days > 0:
            amount = 1.0
            logger.debug(f"    _drug_risk: 'Not currently' - amount was 0 but freq>0, defaulting amount to 1.0")
          risk_score = (freq_days * amount) / months_since_last
          logger.debug(f"    _drug_risk: 'Not currently' -> (freq_days={freq_days} * amount={amount}) / months_since_last={months_since_last} = {risk_score}")
          return risk_score
        else:
          logger.debug(f"    _drug_risk: 'Not currently' but no valid last date -> returning 0.0")
          return 0.0
      logger.debug(f"    _drug_risk: unknown current value '{resp_current}' -> returning 0.0")
      return 0.0

    def _bmi_risk(self, responses: dict) -> float:
      """
      Score BMI risk using DB-driven question options and robust coercion, handling units for height and weight.
      """
      q_weight = "weightvalue"         # e.g., "56"
      q_weight_unit = "weightunit" # e.g., "weightvalue"
      q_height = "heightvalue"         # e.g., "57"
      q_height_unit = "heightunit" # e.g., "heightvalue"

      resp_weight = self._get_response(responses, q_weight, default=None)
      resp_weight_unit = self._get_response(responses, q_weight_unit, default=None)
      resp_height = self._get_response(responses, q_height, default=None)
      resp_height_unit = self._get_response(responses, q_height_unit, default=None)
      
      logger.debug(f"    _bmi_risk: weight={resp_weight} {resp_weight_unit}, height={resp_height} {resp_height_unit}")

      def _coerce_numeric(val):
        if val is None:
          return None
        try:
          return float(val)
        except Exception:
          return None

      weight = _coerce_numeric(resp_weight)
      height = _coerce_numeric(resp_height)
      weight_unit = str(resp_weight_unit).lower() if resp_weight_unit else None
      height_unit = str(resp_height_unit).lower() if resp_height_unit else None

      if not weight or not height or not weight_unit or not height_unit:
        return 0.0  # Cannot score

      # Convert weight to kg if needed
      if "lb" in weight_unit:
        weight = weight * 0.453592
      elif "kg" in weight_unit:
        pass  # already kg
      # Add more conversions if needed

      # Convert height to meters if needed
      if "cm" in height_unit:
        height = height / 100.0
      elif "in" in height_unit:
        height = height * 0.0254
      elif "m" in height_unit:
        pass  # already meters
      # Add more conversions if needed

      if height <= 0:
        return 0.0
      bmi = weight / (height ** 2)
      logger.debug(f"    _bmi_risk: calculated BMI={bmi}")
      
      # Check for athletic/muscular build before applying BMI penalties
      # Research shows athletes can have elevated BMI (25-27) due to muscle mass
      # Conservative approach: only adjust for modest overweight with strong exercise evidence
      is_likely_muscular = False
      max_normal_bmi = 25.0
      muscular_threshold = 27.0  # Conservative upper limit for muscle-related BMI elevation
      
      # Access exercise data directly from responses (passed from health_factor)
      exercise_do = responses.get("exercise")
      exercise_days = responses.get("exercisedayperweek", 0)
      exercise_amount = responses.get("exerciseamount")
      
      try:
        days = int(exercise_days)
      except (ValueError, TypeError):
        days = 0
      
      # Parse exercise amount (hours per session)
      hours_per_session = 0.0
      if exercise_amount:
        try:
          # Try to parse as float first (e.g., "2", "0.5", "1")
          hours_per_session = float(exercise_amount)
        except (ValueError, TypeError):
          # Handle descriptive strings
          amount_str = str(exercise_amount).lower()
          if "more than 2" in amount_str or "2+" in amount_str:
            hours_per_session = 2.5
          elif "2" in amount_str:
            hours_per_session = 2.0
          elif "1" in amount_str:
            hours_per_session = 1.0
          elif "0.5" in amount_str or "30" in amount_str:
            hours_per_session = 0.5
          elif "0.25" in amount_str or "15" in amount_str:
            hours_per_session = 0.25
      
      # Conservative criteria for muscular build adjustment:
      # - BMI between 25-27 (modest overweight range)
      # - Regular exercise (4+ days per week)
      # - Substantial duration (1+ hours per session)
      exercises_regularly = str(exercise_do).lower() in ["yes"] if exercise_do else False
      high_frequency = days >= 4
      substantial_duration = hours_per_session >= 1.0
      
      if (max_normal_bmi < bmi <= muscular_threshold and 
          exercises_regularly and high_frequency and substantial_duration):
        is_likely_muscular = True
        total_hours = days * hours_per_session
        logger.debug(f"    _bmi_risk: High exercise volume detected (days={days}, hours/session={hours_per_session}, total={total_hours:.1f}hrs/week)")
        logger.debug(f"    _bmi_risk: BMI {bmi:.2f} in athletic range (25-{muscular_threshold:.2f}) - likely muscular, no BMI risk penalty")
      elif max_normal_bmi < bmi <= 30:
        logger.debug(f"    _bmi_risk: BMI {bmi:.2f} overweight, exercise insufficient for muscular adjustment (need 4+ days/week AND 1+ hours/session)")
      
      # Standard BMI risk scoring with athletic adjustment
      if bmi < 18.5:
        logger.debug(f"    _bmi_risk: BMI < 18.5 (underweight), returning 2.0")
        return 2.0  # Underweight risk
      elif 18.5 <= bmi < 25:
        logger.debug(f"    _bmi_risk: BMI in normal range (18.5-25), returning 0.0")
        return 0.0  # Normal
      elif 25 <= bmi < 30:
        # If muscular build detected, no risk from BMI
        if is_likely_muscular:
          logger.debug(f"    _bmi_risk: BMI 25-30 (overweight) but muscular build, returning 0.0")
          return 0.0
        else:
          logger.debug(f"    _bmi_risk: BMI 25-30 (overweight), returning 2.0")
          return 2.0
      elif 30 <= bmi < 35:
        logger.debug(f"    _bmi_risk: BMI 30-35 (obese I), returning 5.0")
        return 5.0  # Obese I - no muscular adjustment above BMI 27
      elif 35 <= bmi < 40:
        logger.debug(f"    _bmi_risk: BMI 35-40 (obese II), returning 8.0")
        return 8.0  # Obese II
      else:
        logger.debug(f"    _bmi_risk: BMI >= 40 (obese III), returning 10.0")
        return 10.0  # Obese III

    # --- Risk detection methods for mapping to lookup ---
    def _detect_alcohol_risk(self, responses: dict, sex: str = None) -> list:
      drinks_per_week, multiplier = self._alcohol_risk(responses, sex)
      if drinks_per_week > 0 and multiplier > 0:
        return [("ALC", multiplier)]
      return []

    def _detect_smoking_risk(self, responses: dict) -> list:
      risk = self._smoking_risk(responses)
      if risk > 0:
        return [("SMK", risk)]
      return []

    def _detect_drug_risk(self, responses: dict) -> list:
      risk = self._drug_risk(responses)
      if risk > 0:
        return [("DRG", risk)]
      return []

    def _detect_bmi_risk(self, risk_responses: dict, exercise_data: dict) -> list:
      # Merge exercise data into responses for BMI calculation
      responses_with_exercise = dict(risk_responses)
      if exercise_data:
        # Map exercise_data keys to what _bmi_risk expects
        if 'do' in exercise_data:
          responses_with_exercise['exercise'] = exercise_data['do']
        if 'days' in exercise_data:
          responses_with_exercise['exercisedayperweek'] = exercise_data['days']
        if 'amount' in exercise_data:
          responses_with_exercise['exerciseamount'] = exercise_data['amount']
      
      score = self._bmi_risk(responses_with_exercise)
      logger.debug(f"    _detect_bmi_risk: score={score}, returning {'BMI' if score > 0 else 'nothing'}")
      if score > 0:
        return [("BMI", score)]  # Return as tuple with score as multiplier
      return []

    def _detect_indicator_risks(self, indicators: dict) -> list:
      risks = []
      if indicators.get("hypertension", False):
        risks.append("HBP")
      if indicators.get("high_cholesterol", False):
        risks.append("HTC")
      if indicators.get("high_glucose", False):
        risks.append("HPG")
      return risks

    def _detect_familyhx_risks(self, familyhx: dict, family_condition_keys: list = None) -> list:
      """
      Detect family history-based risk factors.
      
      Maps family history indicators to risk abbreviations:
      - hypertension, stroke/TIA -> HBP (High Blood Pressure)
      - high_cholesterol -> HTC (High Total Cholesterol)
      - diabetes -> HPG (High Plasma Glucose)
      
      Args:
          familyhx: Dict with boolean indicators like {"hypertension": True}
          family_condition_keys: List of condition_key integers from parsed family history
      """
      risks = []
      
      # Check direct boolean indicators
      if familyhx.get("hypertension", False):
        risks.append("HBP")
      if familyhx.get("high_cholesterol", False):
        risks.append("HTC")
      if familyhx.get("diabetes", False):
        risks.append("HPG")
      
      # Check if family conditions include stroke/TIA (cerebrovascular) -> map to HTN risk
      # BUT: Skip this if hypertension (condition_key=32) is already directly in family history
      if family_condition_keys and self.condition_metadata:
        # Check if hypertension is already directly in family history
        has_direct_hypertension = 32 in family_condition_keys
        if has_direct_hypertension:
          logger.debug(f"      [DEBUG] Hypertension (key=32) already in family history, skipping stroke/TIA->HBP mapping")
        else:
          logger.debug(f"      [DEBUG] Checking {len(family_condition_keys)} family conditions for stroke/TIA mapping")
          for condition_key in family_condition_keys:
            condition = self.condition_metadata.get(condition_key)
            if condition:
              condition_name = condition.get('condition_name', condition.get('name', '')).lower()
              logger.debug(f"      [DEBUG] Checking condition_key={condition_key}, name='{condition_name}'")
              # Map cerebrovascular conditions (stroke, TIA) to hypertension risk
              if any(term in condition_name for term in ['cerebrovascular', 'cerebral vascular', 'stroke', 'transient ischemic']):
                if "HBP" not in risks:
                  risks.append("HBP")
                  logger.debug(f"      [DEBUG] ✓ Family history '{condition.get('condition_name', condition.get('name'))}' mapped to HBP risk")
            else:
              logger.warning(f"      [DEBUG] ⚠️  condition_key={condition_key} not found in metadata")
      
      return risks

    # --- Lookup helpers ---
    def _find_risk_lookup_entry_by_id(self, risk_id: str) -> dict:
      """
      Find risk_lookup entry by primary key (risk_id). O(1) lookup.
      """
      return self.risk_lookup.get(risk_id)
    
    def _find_risk_lookup_entry(self, risk_key: str, age_days: int) -> dict:
      """
      Find the risk_lookup entry for a given risk_key (abbrev) and age_days.
      Legacy method - prefer using risk_id directly when available.
      """
      logger.debug(f"    Looking up risk_key='{risk_key}', age_days={age_days}")
      logger.debug(f"    Total lookup entries: {len(self.risk_lookup)}")
      
      for entry in self.risk_lookup.values():
        abbrev = entry.get("risk_abbrev") or entry.get("Factor Abbrev.")
        age_lower = entry.get("age_lower_days") or entry.get("Age Band Affected lower bound (days)", 0)
        age_upper = entry.get("age_upper_days") or entry.get("Age Band Affected upper bound (days)", 99999)
        
        if abbrev == risk_key:
          logger.debug(f"      Found abbrev match: {abbrev}, age range: {age_lower}-{age_upper}")
          if age_lower <= age_days <= age_upper:
            logger.debug(f"      Age in range! Using this entry.")
            return entry
      
      logger.debug(f"    No matching entry found for {risk_key}")
      return None
    
    def _find_matching_risk_id(self, risk_ids: list, age_days: int) -> Optional[str]:
      """
      Find the risk_id from a list that matches the user's age.
      Used for condition-based risk factor mappings.
      
      Args:
          risk_ids: List of risk_id values from condition metadata
          age_days: User's age in days
          
      Returns:
          The matching risk_id or None if no match found
      """
      logger.debug(f"        [DEBUG] Filtering {len(risk_ids)} risk_ids for age={age_days} days")
      logger.debug(f"        [DEBUG] Available risk_ids: {risk_ids}")
      
      for risk_id in risk_ids:
        entry = self.risk_lookup.get(risk_id)
        if entry:
          age_lower = entry.get('age_lower_days', 0)
          age_upper = entry.get('age_upper_days', 99999)
          logger.debug(f"        [DEBUG] Checking {risk_id}: age_range={age_lower}-{age_upper}")
          if age_lower <= age_days <= age_upper:
            logger.debug(f"        [DEBUG] ✓ Matched risk_id: {risk_id}")
            return risk_id
        else:
          logger.warning(f"        [DEBUG] ⚠️  risk_id '{risk_id}' not found in lookup table")
      
      logger.debug(f"        [DEBUG] No matching risk_id found for age {age_days}")
      return None

    def _score_health_condition_risks(self, user_conditions: list, age_days: int, multiplier: float = 1.0) -> float:
      """
      Score risk factors from user's health conditions using efficient risk_id lookup.
      
      Args:
          user_conditions: List of condition_key values user has
          age_days: User's age in days
          multiplier: Risk multiplier (default 1.0 for user conditions, 0.5 for family history)
          
      Returns:
          Sum of risk contributions from health conditions
      """
      if not user_conditions:
        logger.debug(f"    [DEBUG] No user conditions to score")
        return 0.0
      
      total = 0.0
      logger.debug(f"\n    [DEBUG] === Scoring health condition risks ===")
      logger.debug(f"    [DEBUG] Processing {len(user_conditions)} user conditions")
      logger.debug(f"    [DEBUG] User conditions: {user_conditions}")
      logger.debug(f"    [DEBUG] User age: {age_days} days ({age_days/365.25:.1f} years)")
      logger.debug(f"    [DEBUG] Risk multiplier: {multiplier}")
      
      for idx, condition_key in enumerate(user_conditions, 1):
        logger.debug(f"\n      [DEBUG] Condition {idx}/{len(user_conditions)}: key={condition_key}")
        # Get condition metadata
        condition = self.condition_metadata.get(condition_key)
        if not condition:
          continue
        
        # Get risk_factor_mappings (array of risk_id values)
        risk_ids = condition.get('risk_factor_mappings', [])
        if not risk_ids:
          continue
        
        # Find the risk_id that matches user's age
        matching_risk_id = self._find_matching_risk_id(risk_ids, age_days)
        if not matching_risk_id:
          logger.debug(f"      Condition '{condition.get('condition_name')}': No age-appropriate risk factor")
          continue
        
        # Direct O(1) lookup by risk_id
        risk_entry = self._find_risk_lookup_entry_by_id(matching_risk_id)
        if risk_entry:
          risk_factor = float(risk_entry.get('risk_factor', 0))
          age_factor = float(risk_entry.get('age_factor', 0))
          risk_abbrev = risk_entry.get('risk_abbrev', 'UNKNOWN')
          risk_name = risk_entry.get('risk_name', 'Unknown')
          contribution = risk_factor * age_factor * multiplier
          total += contribution
          logger.debug(f"      [DEBUG] ✓ Matched: '{condition.get('name')}' -> {matching_risk_id} ({risk_abbrev}: {risk_name})")
          logger.debug(f"      [DEBUG]   risk_factor={risk_factor:.4f}, age_factor={age_factor:.4f}, multiplier={multiplier}, contribution={contribution:.4f}")
        else:
          logger.warning(f"      [DEBUG] ⚠️  Risk ID {matching_risk_id} not found in lookup table")
      
      logger.debug(f"\n    [DEBUG] Total health condition risk score: {total:.4f}")
      return total

    # --- Main scoring method ---
    def score(self, survey_data: dict, exercise_score: float = 0, nutrition_score: float = 0, exercise_data: dict = None) -> float:
      """
      Compute risk factor from survey_data["risk"].
      For each risk domain, map to the correct risk_lookup entry by age band and apply risk_factor * age_factor * frequency (or 1/months since last use).
      Incorporates indicators, family history, exercise, and nutrition as needed.
      
      Args:
          survey_data: Survey response data
          exercise_score: Pre-calculated exercise score from HealthFactorScorer (normalized [0,1] for v0.2.0, legacy [0,10] for v0.1.0)
          nutrition_score: Pre-calculated nutrition score from HealthFactorScorer (normalized [0,1] for v0.2.0, legacy [0,10] for v0.1.0)
          exercise_data: Exercise details from HealthFactorScorer (do, days, amount)
      """
      logger.debug(f"\n=== DEBUG: RiskFactorScorer.score ===")
      risk_responses = survey_data.get("risk", {})
      logger.debug(f"Risk responses: {list(risk_responses.keys())}")
      age_days = survey_data.get("age_days", 0)
      logger.debug(f"Age days: {age_days}")
      logger.debug(f"Exercise score: {exercise_score}")
      logger.debug(f"Nutrition score: {nutrition_score}")
      logger.debug(f"Exercise data: {exercise_data}")
      indicators = survey_data.get("indicators", {})
      familyhx = survey_data.get("familyhx", {})
      
      # Get family condition keys for enhanced family history risk detection
      family_condition_keys = survey_data.get("family_condition_keys", [])
      
      # Get sex for alcohol risk calculation
      sex = survey_data.get("sex_country", {}).get("sex")

      detected_risks = []
      detected_risks += self._detect_alcohol_risk(risk_responses, sex)
      detected_risks += self._detect_smoking_risk(risk_responses)
      detected_risks += self._detect_drug_risk(risk_responses)
      detected_risks += self._detect_bmi_risk(risk_responses, exercise_data)  # Already returns tuples
      detected_risks += [(rk, 1) for rk in self._detect_indicator_risks(indicators)]
      detected_risks += [(rk, 1) for rk in self._detect_familyhx_risks(familyhx, family_condition_keys)]
      
      # Physical inactivity: low exercise score indicates inactivity
      # Support both legacy [0,10] and normalized [0,1] scales
      exercise_threshold = 0.2 if exercise_score <= 1.0 else 2.0
      if exercise_score < exercise_threshold:
        detected_risks.append(("PHI", 1))  # Physical inactivity
      
      # Dietary risks: only flag poor diet
      # Legacy: Yes=10, Unsure=7.5, No=5.0 -> threshold 7.5
      # Normalized: Yes=1.0, Unsure=0.6, No=0.3 -> threshold 0.6
      nutrition_threshold = 0.6 if nutrition_score <= 1.0 else 7.5
      if nutrition_score < nutrition_threshold:
        detected_risks.append(("DTR", 1))  # Dietary risks

      logger.debug(f"Detected risks (before deduplication): {detected_risks}")
      
      # Deduplicate risks: keep the highest multiplier for each risk key
      risk_dict = {}
      for risk_key, multiplier in detected_risks:
        if risk_key not in risk_dict or multiplier > risk_dict[risk_key]:
          risk_dict[risk_key] = multiplier
      detected_risks = [(k, v) for k, v in risk_dict.items()]
      logger.debug(f"Detected risks (after deduplication): {detected_risks}")
      
      total_risk = 0.0
      
      # Score health condition-based risks (uses efficient risk_id lookup)
      user_conditions = survey_data.get("comorbidity", {}).get("conditions", [])
      logger.debug(f"\n[DEBUG] Checking for health condition-based risks...")
      if user_conditions:
        logger.debug(f"[DEBUG] Found {len(user_conditions)} user conditions, scoring with risk_id mappings...")
        condition_risk = self._score_health_condition_risks(user_conditions, age_days, multiplier=1.0)
        logger.debug(f"[DEBUG] ✓ Health condition risk contribution: {condition_risk:.4f}")
        total_risk += condition_risk
      else:
        logger.debug(f"[DEBUG] No user conditions found for risk scoring")
      
      # Score FAMILY HISTORY condition-based risks (with reduced weight)
      # comorbidity_factor.score() stores parsed family conditions in survey_data
      family_conditions = survey_data.get("family_condition_keys", [])
      logger.debug(f"\n[DEBUG] Checking for family history condition-based risks...")
      if family_conditions:
        logger.debug(f"[DEBUG] Found {len(family_conditions)} family history conditions, scoring with risk_id mappings...")
        logger.debug(f"[DEBUG] Applying 0.5 multiplier for family history (genetic predisposition)")
        family_condition_risk = self._score_health_condition_risks(family_conditions, age_days, multiplier=0.5)
        logger.debug(f"[DEBUG] ✓ Family history condition risk contribution: {family_condition_risk:.4f}")
        total_risk += family_condition_risk
      else:
        logger.debug(f"[DEBUG] No family history conditions found for risk scoring")
      
      # Score traditional detected risks (uses risk_abbrev lookup)
      for risk_key, factor in detected_risks:
        entry = self._find_risk_lookup_entry(risk_key, age_days)
        if entry:
          # Handle both old and new column naming conventions
          risk_factor_value = float(entry.get("risk_factor") or entry.get("Risk Factor", 0))
          age_factor_value = float(entry.get("age_factor") or entry.get("Age Factor", 0))
          # Apply the factor multiplier (important for graduated risks like alcohol)
          risk_contribution = risk_factor_value * age_factor_value * (factor if factor else 1)
          logger.debug(f"  Risk {risk_key}: multiplier={factor}, risk_factor={risk_factor_value}, age_factor={age_factor_value}, contribution={risk_contribution}")
          total_risk += risk_contribution
        else:
          logger.debug(f"  Risk {risk_key}: No lookup entry found")
      
      # Return negative value for parabola model (downward-opening parabola)
      total_risk_negative = -abs(total_risk)
      logger.debug(f"Total Risk Factor (sum): {total_risk}")
      logger.debug(f"Total Risk Factor (negative for parabola): {total_risk_negative}")
      return total_risk_negative
