import numpy as np
from datetime import datetime
from dateutil import relativedelta
from typing import Dict, Any, Optional


class RiskFactorScorer:
    """
    Redesigned Risk Factor Scorer - v0.2.0
    
    Outputs R ∈ [0, 1] where:
    - 0 = no risk exposure
    - 1 = maximum observed risk burden
    
    Key changes from v0.1.0:
    - Removed negative sign (no longer pre-formatted as curvature)
    - All components normalized to [0, 1]
    - Uses GBD rank-based weights as multipliers (not geometric coefficients)
    - Family history used as metadata to modulate other risks
    - Pure burden index, independent of downstream geometry
    """

    def __init__(
        self,
        question_map: Dict[str, int],
        question_options: Dict[str, Dict[str, Any]] = None,
        risk_lookup: Optional[Dict[str, dict]] = None,
        condition_metadata: Dict[int, Dict[str, Any]] = None
    ):
        self.question_map = question_map
        self.question_options = question_options or {}
        self.risk_lookup = risk_lookup or {}
        self.condition_metadata = condition_metadata or {}

    # --- Helper methods for question mapping and response ---
    def _get_question_key(self, question_id: str) -> Optional[int]:
        """Get the numeric question_key for a given question_id."""
        return self.question_map.get(question_id)

    def _get_response(self, responses: Dict[int, Any], question_id: str, default: Any = None) -> Any:
        """Return the response for a logical question_id using the question_map."""
        q_key = self._get_question_key(question_id)
        if q_key is None:
            return default
        return responses.get(q_key, default)

    # --- Normalized risk component methods ---
    
    def _smoking_risk_normalized(self, responses: dict) -> float:
        """
        Normalized smoking risk: r_smoking ∈ [0, 1]
        
        Returns:
            0.0 = no smoking
            1.0 = extreme heavy smoker (7 days/week × 3 packs/day = 21 pack-weeks)
        """
        q_current = "smoke"
        q_freq = "smokedayperweek"
        q_amount = "smokeamount"
        q_last = "smokelastdate"

        resp_current = self._get_response(responses, q_current, default=None)
        resp_freq = self._get_response(responses, q_freq, default=None)
        resp_amount = self._get_response(responses, q_amount, default=None)
        resp_last = self._get_response(responses, q_last, default=None)
        
        if resp_current == "No" or resp_current is None:
            return 0.0
        
        # Parse frequency and amount
        try:
            freq_days = float(resp_freq) if resp_freq is not None else 0
        except (ValueError, TypeError):
            freq_days = 0
        
        try:
            amount = float(resp_amount) if resp_amount is not None else 0
        except (ValueError, TypeError):
            amount = 0
        
        if resp_current == "Yes":
            intensity = freq_days * amount
            max_intensity = 21.0  # 7 days × 3 packs = extreme heavy smoker
            r_smoking = min(1.0, intensity / max_intensity)
            return r_smoking
        
        if resp_current == "Not currently":
            base_intensity = freq_days * amount
            months_since = None
            if resp_last:
                try:
                    dt = datetime.strptime(resp_last, "%Y-%m-%d")
                    now = datetime.now()
                    delta = relativedelta.relativedelta(now, dt)
                    months_since = delta.years * 12 + delta.months
                except Exception:
                    months_since = None
            
            if months_since and months_since > 0:
                max_intensity = 21.0
                decay = base_intensity / (max_intensity * max(1, months_since))
                r_smoking = min(1.0, decay)
                return r_smoking
            else:
                return 0.0
        
        return 0.0

    def _alcohol_risk_normalized(self, responses: dict, sex: str = None) -> float:
        """
        Normalized alcohol risk: r_alcohol ∈ [0, 1]
        Gender-adjusted using NIAAA heavy drinking thresholds
        
        Returns:
            0.0 = no drinking or below threshold
            1.0 = at or above heavy drinking threshold
        """
        q_current = "alcohol"
        q_freq = "alcoholdayperweek"
        q_amount = "alcoholamount"
        q_last = "alcohollastdate"

        resp_current = self._get_response(responses, q_current, default=None)
        resp_freq = self._get_response(responses, q_freq, default=None)
        resp_amount = self._get_response(responses, q_amount, default=None)
        resp_last = self._get_response(responses, q_last, default=None)
        
        if resp_current == "No" or resp_current is None:
            return 0.0
        
        # Parse frequency and amount
        try:
            freq_days = float(resp_freq) if resp_freq is not None else 0
        except (ValueError, TypeError):
            freq_days = 0
        
        try:
            amount = float(resp_amount) if resp_amount is not None else 0
        except (ValueError, TypeError):
            amount = 0
        
        drinks_per_week = freq_days * amount
        
        # Determine heavy drinking threshold (NIAAA)
        gender = str(sex).strip().lower() if sex else "unknown"
        if "female" in gender or "woman" in gender:
            threshold = 8.0
        elif "male" in gender or "man" in gender:
            threshold = 15.0
        else:
            threshold = 8.0  # Conservative default
        
        if resp_current == "Yes":
            r_alcohol = min(1.0, drinks_per_week / threshold)
            return r_alcohol
        
        if resp_current == "Not currently":
            months_since = None
            if resp_last:
                try:
                    dt = datetime.strptime(resp_last, "%Y-%m-%d")
                    now = datetime.now()
                    delta = relativedelta.relativedelta(now, dt)
                    months_since = delta.years * 12 + delta.months
                except Exception:
                    months_since = None
            
            if months_since and months_since > 0:
                base_drinks = drinks_per_week
                decay = base_drinks / (threshold * max(1, months_since))
                r_alcohol = min(1.0, decay)
                print(f"    _alcohol_risk_normalized: 'Not currently' -> decay={decay:.3f}, months={months_since}")
                return r_alcohol
            else:
                return 0.0
        
        return 0.0

    def _drug_risk_normalized(self, responses: dict) -> float:
        """
        Normalized recreational drug risk: r_drugs ∈ [0, 1]
        
        Returns:
            0.0 = no drug use
            1.0 = extreme usage (7 days/week × 5 times/day = 35)
        """
        q_current = "recdrugs"
        q_freq = "drugfrequency"
        q_amount = "drugamount"
        q_last = "druglastdate"

        resp_current = self._get_response(responses, q_current, default=None)
        resp_freq = self._get_response(responses, q_freq, default=None)
        resp_amount = self._get_response(responses, q_amount, default=None)
        resp_last = self._get_response(responses, q_last, default=None)
        
        if resp_current == "No" or resp_current is None:
            return 0.0
        
        # Parse frequency and amount
        try:
            freq_days = float(resp_freq) if resp_freq is not None else 0
        except (ValueError, TypeError):
            freq_days = 0
        
        try:
            amount = float(resp_amount) if resp_amount is not None else 0
        except (ValueError, TypeError):
            amount = 0
        
        # Default amount to 1 if missing but frequency > 0
        if amount == 0 and freq_days > 0:
            amount = 1.0
        
        if resp_current == "Yes":
            intensity = freq_days * amount
            max_intensity = 35.0  # 7 days × 5 times = extreme usage
            r_drugs = min(1.0, intensity / max_intensity)

            return r_drugs
        
        if resp_current == "Not currently":
            base_intensity = freq_days * amount
            months_since = None
            if resp_last:
                try:
                    dt = datetime.strptime(resp_last, "%Y-%m-%d")
                    now = datetime.now()
                    delta = relativedelta.relativedelta(now, dt)
                    months_since = delta.years * 12 + delta.months
                except Exception:
                    months_since = None
            
            if months_since and months_since > 0:
                max_intensity = 35.0
                decay = base_intensity / (max_intensity * max(1, months_since))
                r_drugs = min(1.0, decay)

                return r_drugs
            else:
                return 0.0
        
        return 0.0

    def _bmi_risk_normalized(self, responses: dict, exercise_data: dict = None) -> float:
        """
        Normalized BMI risk: r_bmi ∈ [0, 1]
        Uses U-curve with optimal range [18.5, 24.9]
        
        Returns:
            0.0 = optimal BMI
            1.0 = extreme deviation (underweight < 12.5 or obese III ≥ 40)
        """
        q_weight = "weightvalue"
        q_weight_unit = "weightunit"
        q_height = "heightvalue"
        q_height_unit = "heightunit"

        resp_weight = self._get_response(responses, q_weight, default=None)
        resp_weight_unit = self._get_response(responses, q_weight_unit, default=None)
        resp_height = self._get_response(responses, q_height, default=None)
        resp_height_unit = self._get_response(responses, q_height_unit, default=None)
        
        print(f"    _bmi_risk_normalized: weight={resp_weight} {resp_weight_unit}, height={resp_height} {resp_height_unit}")

        # Parse numeric values
        try:
            weight = float(resp_weight) if resp_weight else None
        except (ValueError, TypeError):
            weight = None
        
        try:
            height = float(resp_height) if resp_height else None
        except (ValueError, TypeError):
            height = None
        
        weight_unit = str(resp_weight_unit).lower() if resp_weight_unit else None
        height_unit = str(resp_height_unit).lower() if resp_height_unit else None

        if not weight or not height or not weight_unit or not height_unit:
            return 0.0  # Cannot calculate

        # Convert weight to kg
        if "lb" in weight_unit:
            weight = weight * 0.453592
        
        # Convert height to meters
        if "cm" in height_unit:
            height = height / 100.0
        elif "in" in height_unit:
            height = height * 0.0254
        
        if height <= 0:
            return 0.0
        
        bmi = weight / (height ** 2)
        print(f"    _bmi_risk_normalized: calculated BMI={bmi:.2f}")
        
        # Check for athletic build (BMI 25-27 with high exercise)
        is_likely_muscular = False
        if 25.0 < bmi <= 27.0 and exercise_data:
            exercise_do = exercise_data.get('do')
            exercise_days = exercise_data.get('days', 0)
            exercise_amount = exercise_data.get('amount')
            
            try:
                days = int(exercise_days)
            except (ValueError, TypeError):
                days = 0
            
            # Parse hours per session
            try:
                hours = float(exercise_amount) if exercise_amount else 0
            except (ValueError, TypeError):
                # Try parsing descriptive strings
                amount_str = str(exercise_amount).lower()
                if "more than 2" in amount_str or "2+" in amount_str:
                    hours = 2.5
                elif "2" in amount_str:
                    hours = 2.0
                elif "1" in amount_str:
                    hours = 1.0
                elif "0.5" in amount_str or "30" in amount_str:
                    hours = 0.5
                elif "0.25" in amount_str or "15" in amount_str:
                    hours = 0.25
                else:
                    hours = 0
            
            # Athletic criteria: 4+ days/week, 1+ hours/session
            if str(exercise_do).lower() == "yes" and days >= 4 and hours >= 1.0:
                is_likely_muscular = True
                print(f"    _bmi_risk_normalized: Athletic build detected (days={days}, hours={hours:.1f})")
        
        # Normalized BMI risk (U-curve)
        if bmi < 18.5:
            # Underweight: linear scaling from 18.5 down to 12.5 (severe)
            deviation = 18.5 - bmi
            r_bmi = min(1.0, deviation / 6.0)  # 6.0 = 18.5 - 12.5
            print(f"    _bmi_risk_normalized: Underweight -> deviation={deviation:.2f}, risk={r_bmi:.3f}")
            return r_bmi
        elif 18.5 <= bmi < 25.0:
            # Optimal range
            print(f"    _bmi_risk_normalized: Optimal range -> risk=0.0")
            return 0.0
        elif 25.0 <= bmi < 30.0:
            # Overweight (unless athletic)
            if is_likely_muscular:
                print(f"    _bmi_risk_normalized: Overweight but muscular -> risk=0.0")
                return 0.0
            else:
                # Linear scaling: 25-30 maps to 0.2-0.4
                r_bmi = 0.2 + ((bmi - 25.0) / 5.0) * 0.2
                print(f"    _bmi_risk_normalized: Overweight -> risk={r_bmi:.3f}")
                return r_bmi
        elif 30.0 <= bmi < 35.0:
            # Obese I: 0.5-0.7
            r_bmi = 0.5 + ((bmi - 30.0) / 5.0) * 0.2
            print(f"    _bmi_risk_normalized: Obese I -> risk={r_bmi:.3f}")
            return r_bmi
        elif 35.0 <= bmi < 40.0:
            # Obese II: 0.7-0.9
            r_bmi = 0.7 + ((bmi - 35.0) / 5.0) * 0.2
            print(f"    _bmi_risk_normalized: Obese II -> risk={r_bmi:.3f}")
            return r_bmi
        else:
            # Obese III: ≥ 40 = 1.0
            print(f"    _bmi_risk_normalized: Obese III -> risk=1.0")
            return 1.0

    def _physical_inactivity_risk_normalized(self, exercise_score: float) -> float:
        """
        Normalized physical inactivity risk: r_inactivity ∈ [0, 1]
        Based on exercise score from health_factor
        
        Args:
            exercise_score: From health_factor (typically 0-10 scale)
        
        Returns:
            1.0 = no exercise (score 0)
            0.0 = optimal exercise (score ≥ 8)
        """
        # Assuming exercise_score is on 0-10 scale
        # Map inversely: low exercise = high risk
        if exercise_score >= 8.0:
            r_inactivity = 0.0
        elif exercise_score <= 0.0:
            r_inactivity = 1.0
        else:
            # Linear inverse mapping
            r_inactivity = 1.0 - (exercise_score / 8.0)
        
        print(f"    _physical_inactivity_risk_normalized: exercise_score={exercise_score:.2f} -> risk={r_inactivity:.3f}")
        return r_inactivity

    def _diet_risk_normalized(self, nutrition_score: float) -> float:
        """
        Normalized diet risk: r_diet ∈ [0, 1]
        Based on nutrition score from health_factor
        
        Args:
            nutrition_score: From health_factor (typically 5.0-10.0 scale)
        
        Returns:
            1.0 = poor diet (score 5.0)
            0.0 = optimal diet (score 10.0)
        """
        # Assuming nutrition_score: Yes=10, Unsure=7.5, No=5.0
        if nutrition_score >= 10.0:
            r_diet = 0.0
        elif nutrition_score <= 5.0:
            r_diet = 1.0
        else:
            # Linear inverse mapping from [5, 10] to [1, 0]
            r_diet = (10.0 - nutrition_score) / 5.0
        
        print(f"    _diet_risk_normalized: nutrition_score={nutrition_score:.2f} -> risk={r_diet:.3f}")
        return r_diet

    # --- Clinical indicator risks ---
    
    def _detect_indicator_risks(self, indicators: dict) -> list:
        """
        Detect clinical biomarker risks from user-reported indicators.
        
        Args:
            indicators: Dict with boolean flags (e.g., {"hypertension": True})
        
        Returns:
            List of (risk_abbrev, normalized_value) tuples
            Binary risks return 1.0 when present
        """
        risks = []
        if indicators.get("hypertension", False):
            risks.append(("HBP", 1.0))
            print(f"      Indicator detected: Hypertension (HBP)")
        if indicators.get("high_cholesterol", False):
            risks.append(("HTC", 1.0))
            print(f"      Indicator detected: High cholesterol (HTC)")
        if indicators.get("high_glucose", False):
            risks.append(("HPG", 1.0))
            print(f"      Indicator detected: High glucose (HPG)")
        return risks
    
    def _detect_familyhx_risks(self, familyhx: dict, family_condition_keys: list = None) -> list:
        """
        Detect family history-based risk factors.
        
        Maps family history to clinical indicator risks with reduced weight (0.5).
        
        Args:
            familyhx: Dict with boolean indicators like {"hypertension": True}
            family_condition_keys: List of condition_key integers from parsed family history
        
        Returns:
            List of (risk_abbrev, normalized_value) tuples
            Family history returns 0.5 (genetic predisposition, not current condition)
        """
        risks = []
        
        # Check direct boolean indicators (50% weight for family history)
        if familyhx.get("hypertension", False):
            risks.append(("HBP", 0.5))
            print(f"      Family history detected: Hypertension (HBP, 0.5)")
        if familyhx.get("high_cholesterol", False):
            risks.append(("HTC", 0.5))
            print(f"      Family history detected: High cholesterol (HTC, 0.5)")
        if familyhx.get("diabetes", False):
            risks.append(("HPG", 0.5))
            print(f"      Family history detected: Diabetes (HPG, 0.5)")
        
        # Map cerebrovascular family conditions to hypertension risk
        if family_condition_keys and self.condition_metadata:
            # Check if hypertension already directly in family history
            has_direct_hypertension = 32 in family_condition_keys
            
            if not has_direct_hypertension:
                for condition_key in family_condition_keys:
                    condition = self.condition_metadata.get(condition_key)
                    if condition:
                        condition_name = condition.get('condition_name', condition.get('name', '')).lower()
                        # Map stroke/TIA to hypertension risk
                        if any(term in condition_name for term in ['cerebrovascular', 'cerebral vascular', 'stroke', 'transient ischemic']):
                            # Check if HBP not already in risks
                            if not any(r[0] == "HBP" for r in risks):
                                risks.append(("HBP", 0.5))
                                print(f"      Family history: '{condition.get('condition_name')}' -> HBP (0.5)")
                                break
        
        return risks
    
    # --- Condition-based risk scoring ---
    
    def _find_matching_risk_id(self, risk_ids: list, age_days: int) -> Optional[str]:
        """
        Find the risk_id from a list that matches the user's age.
        
        Args:
            risk_ids: List of risk_id values from condition metadata
            age_days: User's age in days
        
        Returns:
            The matching risk_id or None if no match found
        """
        for risk_id in risk_ids:
            entry = self.risk_lookup.get(risk_id)
            if entry:
                age_lower = entry.get('age_lower_days', 0)
                age_upper = entry.get('age_upper_days', 99999)
                if age_lower <= age_days <= age_upper:
                    return risk_id
        return None
    
    def _score_health_condition_risks_normalized(
        self, 
        user_conditions: list, 
        age_days: int, 
        multiplier: float = 1.0
    ) -> float:
        """
        Score risk contributions from user's health conditions with normalization.
        
        Args:
            user_conditions: List of condition_key values user has
            age_days: User's age in days
            multiplier: Risk multiplier (1.0 for user, 0.5 for family history)
        
        Returns:
            Normalized risk contribution ∈ [0, ~1] from health conditions
        """
        if not user_conditions:
            return 0.0
        
        total = 0.0
        print(f"\n    === Scoring health condition risks ===")
        print(f"    Processing {len(user_conditions)} conditions")
        print(f"    Age: {age_days} days ({age_days/365.25:.1f} years)")
        print(f"    Multiplier: {multiplier}")
        
        for idx, condition_key in enumerate(user_conditions, 1):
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
                continue
            
            # Lookup risk entry
            risk_entry = self.risk_lookup.get(matching_risk_id)
            if risk_entry:
                risk_factor = float(risk_entry.get('risk_factor', 0))
                age_factor = float(risk_entry.get('age_factor', 0))
                
                # Normalize: typical risk_factor × age_factor ranges 0.01 - 1.5
                # We'll normalize by dividing by 1.5 (observed max)
                raw_contribution = risk_factor * age_factor * multiplier
                normalized_contribution = min(1.0, raw_contribution / 1.5)
                
                total += normalized_contribution
                
                risk_abbrev = risk_entry.get('risk_abbrev', 'UNKNOWN')
                risk_name = risk_entry.get('risk_name', 'Unknown')
                condition_name = condition.get('condition_name', condition.get('name', 'Unknown'))
                
                print(f"      Condition {idx}: {condition_name}")
                print(f"        -> {risk_abbrev} ({risk_name})")
                print(f"        risk_factor={risk_factor:.4f}, age_factor={age_factor:.4f}")
                print(f"        raw={raw_contribution:.4f}, normalized={normalized_contribution:.4f}")
        
        print(f"    Total condition risk: {total:.4f}")
        return total
    
    # --- GBD weight lookup ---
    
    def _get_gbd_weight(self, risk_abbrev: str, age_days: int) -> float:
        """
        Get GBD rank-based weight for a risk factor at given age.
        
        Args:
            risk_abbrev: Risk abbreviation (e.g., "SMK", "ALC", "BMI")
            age_days: User's age in days
        
        Returns:
            Weight v ∈ [0, 1] based on rank (1.0 for #1, 0.9 for #2, ..., 0.1 for #10)
            Returns 0.5 as default if not found in lookup
        """
        for risk_id, entry in self.risk_lookup.items():
            abbrev = entry.get("risk_abbrev") or entry.get("Factor Abbrev.")
            age_lower = entry.get("age_lower_days") or entry.get("Age Band Affected lower bound (days)", 0)
            age_upper = entry.get("age_upper_days") or entry.get("Age Band Affected upper bound (days)", 99999)
            
            if abbrev == risk_abbrev and age_lower <= age_days <= age_upper:
                # Get determinant weight (rank-based: 1.0, 0.9, ..., 0.1)
                # This is stored in the risk_lookup table
                weight = float(entry.get("risk_factor", 0.5))  # Use risk_factor column as weight
                print(f"      GBD weight for {risk_abbrev} at age {age_days} days: {weight:.2f}")
                return weight
        
        # Default weight if not found
        print(f"      GBD weight for {risk_abbrev} not found, using default 0.5")
        return 0.5

    # --- Family history metadata integration ---
    
    def _modulate_risk_by_family_history(
        self, 
        base_risk: float, 
        family_condition_keys: list,
        relevant_condition_categories: list
    ) -> float:
        """
        Modulate a risk component based on family history.
        
        Args:
            base_risk: Baseline risk value [0, 1]
            family_condition_keys: List of condition keys from family history
            relevant_condition_categories: List of condition categories to check
                (e.g., ["cardiovascular", "diabetes"] for glucose risk)
        
        Returns:
            Modulated risk (increased if family history present)
        """
        if not family_condition_keys or not self.condition_metadata:
            return base_risk
        
        # Check if any family conditions match relevant categories
        has_family_history = False
        for condition_key in family_condition_keys:
            condition = self.condition_metadata.get(condition_key)
            if condition:
                category = condition.get('condition_category', '').lower()
                if any(cat in category for cat in relevant_condition_categories):
                    has_family_history = True
                    break
        
        if has_family_history:
            # Increase risk by 50% if family history present (capped at 1.0)
            modulated_risk = min(1.0, base_risk * 1.5)
            print(f"      Family history modulation: {base_risk:.3f} -> {modulated_risk:.3f}")
            return modulated_risk
        
        return base_risk

    # --- Main scoring method ---
    
    def score(
        self, 
        survey_data: dict, 
        exercise_score: float = 0, 
        nutrition_score: float = 0, 
        exercise_data: dict = None
    ) -> tuple:
        """
        Compute normalized risk index R ∈ [0, 1]
        
        Args:
            survey_data: Survey response data
            exercise_score: Pre-calculated exercise score from HealthFactorScorer
            nutrition_score: Pre-calculated nutrition score from HealthFactorScorer
            exercise_data: Exercise details (do, days, amount)
        
        Returns:
            (R, r_components) where:
            - R ∈ [0, 1] where 0 = no risk, 1 = maximum risk burden
            - r_components: dict with all component values for latent factor tracking
        """
        print(f"\n=== DEBUG: RiskFactorScorer.score (v0.2.0 Redesigned) ===")
        
        risk_responses = survey_data.get("risk", {})
        age_days = survey_data.get("age_days", 0)
        sex = survey_data.get("sex_country", {}).get("sex")
        family_condition_keys = survey_data.get("family_condition_keys", [])
        indicators = survey_data.get("indicators", {})
        familyhx = survey_data.get("familyhx", {})
        
        print(f"Age: {age_days} days ({age_days/365.25:.1f} years)")
        print(f"Sex: {sex}")
        print(f"Family history conditions: {len(family_condition_keys)}")
        
        # === Behavioral & Environmental Risks ===
        print(f"\n--- Behavioral/Environmental Risks ---")
        r_smoking = self._smoking_risk_normalized(risk_responses)
        r_alcohol = self._alcohol_risk_normalized(risk_responses, sex)
        r_drugs = self._drug_risk_normalized(risk_responses)
        r_bmi = self._bmi_risk_normalized(risk_responses, exercise_data)
        r_inactivity = self._physical_inactivity_risk_normalized(exercise_score)
        r_diet = self._diet_risk_normalized(nutrition_score)
        
        # Get GBD weights for behavioral risks
        v_smoking = self._get_gbd_weight("SMK", age_days) if r_smoking > 0 else 0
        v_alcohol = self._get_gbd_weight("ALC", age_days) if r_alcohol > 0 else 0
        v_drugs = self._get_gbd_weight("DRG", age_days) if r_drugs > 0 else 0
        v_bmi = self._get_gbd_weight("BMI", age_days) if r_bmi > 0 else 0
        v_inactivity = self._get_gbd_weight("PHI", age_days) if r_inactivity > 0 else 0
        v_diet = self._get_gbd_weight("DTR", age_days) if r_diet > 0 else 0
        
        # === Clinical Indicator Risks ===
        print(f"\n--- Clinical Indicator Risks ---")
        indicator_risks = self._detect_indicator_risks(indicators)
        family_risks = self._detect_familyhx_risks(familyhx, family_condition_keys)
        
        # Merge indicator and family risks (keep highest value per risk)
        clinical_risk_dict = {}
        for risk_abbrev, value in indicator_risks + family_risks:
            if risk_abbrev not in clinical_risk_dict or value > clinical_risk_dict[risk_abbrev]:
                clinical_risk_dict[risk_abbrev] = value
        
        # Get GBD weights for clinical risks
        clinical_contributions = []
        for risk_abbrev, r_value in clinical_risk_dict.items():
            v_clinical = self._get_gbd_weight(risk_abbrev, age_days)
            contribution = v_clinical * r_value
            clinical_contributions.append((risk_abbrev, r_value, v_clinical, contribution))
            print(f"  {risk_abbrev}: r={r_value:.2f}, v={v_clinical:.2f}, contrib={contribution:.4f}")
        
        # === Health Condition Risks ===
        print(f"\n--- Health Condition Risks ---")
        user_conditions = survey_data.get("comorbidity", {}).get("conditions", [])
        condition_risk_user = 0.0
        condition_risk_family = 0.0
        
        if user_conditions:
            print(f"  User conditions: {len(user_conditions)}")
            condition_risk_user = self._score_health_condition_risks_normalized(
                user_conditions, age_days, multiplier=1.0
            )
        
        if family_condition_keys:
            print(f"  Family conditions: {len(family_condition_keys)}")
            condition_risk_family = self._score_health_condition_risks_normalized(
                family_condition_keys, age_days, multiplier=0.5
            )
        
        # === Compute Total Risk ===
        print(f"\n=== Risk Components Summary ===")
        
        # Behavioral risks (weighted)
        behavioral_risk = (v_smoking * r_smoking + 
                          v_alcohol * r_alcohol + 
                          v_drugs * r_drugs + 
                          v_bmi * r_bmi + 
                          v_inactivity * r_inactivity + 
                          v_diet * r_diet)
        
        # Clinical risks (weighted)
        clinical_risk = sum(contrib for _, _, _, contrib in clinical_contributions)
        
        # Condition risks (already normalized)
        condition_risk = condition_risk_user + condition_risk_family
        
        # Total risk (sum of all components)
        R_total = behavioral_risk + clinical_risk + condition_risk
        
        # Normalize to [0, 1] by dividing by empirical maximum
        # Observed max is typically around 3.0-4.0 for extreme cases
        # We'll use 3.0 as normalizing constant
        R_normalized = min(1.0, R_total / 3.0)
        
        print(f"\n  Behavioral risks: {behavioral_risk:.4f}")
        print(f"    Smoking:      r={r_smoking:.3f}, v={v_smoking:.2f}, contrib={v_smoking * r_smoking:.4f}")
        print(f"    Alcohol:      r={r_alcohol:.3f}, v={v_alcohol:.2f}, contrib={v_alcohol * r_alcohol:.4f}")
        print(f"    Drugs:        r={r_drugs:.3f}, v={v_drugs:.2f}, contrib={v_drugs * r_drugs:.4f}")
        print(f"    BMI:          r={r_bmi:.3f}, v={v_bmi:.2f}, contrib={v_bmi * r_bmi:.4f}")
        print(f"    Inactivity:   r={r_inactivity:.3f}, v={v_inactivity:.2f}, contrib={v_inactivity * r_inactivity:.4f}")
        print(f"    Diet:         r={r_diet:.3f}, v={v_diet:.2f}, contrib={v_diet * r_diet:.4f}")
        
        print(f"\n  Clinical risks: {clinical_risk:.4f}")
        for risk_abbrev, r_value, v_value, contrib in clinical_contributions:
            print(f"    {risk_abbrev}: r={r_value:.2f}, v={v_value:.2f}, contrib={contrib:.4f}")
        
        print(f"\n  Condition risks: {condition_risk:.4f}")
        print(f"    User conditions: {condition_risk_user:.4f}")
        print(f"    Family conditions: {condition_risk_family:.4f}")
        
        print(f"\n  Raw total: {R_total:.4f}")
        print(f"  Normalized R: {R_normalized:.4f}")
        print(f"\n✓ Risk Index R ∈ [0, 1]: {R_normalized:.4f}")
        
        # Package components for latent factor tracking
        r_components = {
            'smoking': r_smoking,
            'smoking_gbd_weight': v_smoking,
            'alcohol': r_alcohol,
            'alcohol_gbd_weight': v_alcohol,
            'drugs': r_drugs,
            'drugs_gbd_weight': v_drugs,
            'bmi': r_bmi,
            'bmi_gbd_weight': v_bmi,
            'physical_inactivity': r_inactivity,
            'physical_inactivity_gbd_weight': v_inactivity,
            'diet': r_diet,
            'diet_gbd_weight': v_diet,
            'total': R_normalized,
            'behavioral_subtotal': behavioral_risk,
            'clinical_subtotal': clinical_risk + condition_risk
        }
        
        # Add clinical indicators if present
        for risk_abbrev, r_value, v_value, contrib in clinical_contributions:
            if risk_abbrev == 'HBP':
                r_components['high_bp'] = r_value
                r_components['high_bp_gbd_weight'] = v_value
            elif risk_abbrev == 'HCL':
                r_components['high_cholesterol'] = r_value
                r_components['high_cholesterol_gbd_weight'] = v_value
            elif risk_abbrev == 'HGL':
                r_components['high_glucose'] = r_value
                r_components['high_glucose_gbd_weight'] = v_value
        
        return (R_normalized, r_components)
