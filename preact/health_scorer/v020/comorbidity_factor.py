from typing import Dict, Any, Optional
import json

class ComorbidityFactorScorer:
    """
    Scores comorbidity using normalized Charlson Comorbidity Index.
    
    This is the v0.2.0 redesigned version that returns C ∈ [0,1].
    
    Question structure (from actual survey):
    - havechronic (q8): "Yes", "No", "I'd prefer not to answer"
    - comorbidity (q9): Array of condition_key values from dim_comorbidity
    - familyhistorychronic (q10): "Yes", "No", "I'd prefer not to answer"
    - familyhistory (q11): JSON with structure {relative_key: [condition_keys]}
        Example: {"1": [2, 5], "3": [8]}
        relative_key references dim_relative(relative_key)
        condition_key references dim_health_conditions(condition_key)
    
    Formula: C = min(1, (personal_score + family_score) / C_MAX)
    where C_MAX = 10.0 (assuming max Charlson score of ~10 for severe cases)
    """
    
    # Maximum Charlson score for normalization
    C_MAX = 10.0
    
    def __init__(
        self,
        question_map: Dict[str, int],
        charlson_weights: Dict[int, float],  # Map of condition_key to Charlson weight
        relative_multipliers: Dict[int, float] = None  # Map of relative_key to multiplier
    ):
        self.question_map = question_map
        self.charlson_weights = charlson_weights
        self.relative_multipliers = relative_multipliers or self._default_relative_multipliers()
    
    def _default_relative_multipliers(self) -> Dict[int, float]:
        """
        Default multipliers for family history by relative type.
        
        Based on typical inheritance patterns:
        - Immediate relatives (parents, siblings, children): higher multiplier
        - Extended relatives (grandparents, aunts, uncles): lower multiplier
        
        Typical dim_relative mapping:
        1 = Mother
        2 = Father
        3 = Sibling
        4 = Child
        5 = Grandparent
        6 = Aunt/Uncle
        7 = Cousin
        """
        return {
            1: 0.50,  # Mother (immediate)
            2: 0.50,  # Father (immediate)
            3: 0.50,  # Sibling (immediate)
            4: 0.50,  # Child (immediate)
            5: 0.25,  # Grandparent (extended)
            6: 0.25,  # Aunt/Uncle (extended)
            7: 0.15,  # Cousin (distant)
        }
    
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
        Compute normalized Charlson Comorbidity Index from survey_data["health"].
        
        Returns: (comorbidity_score_normalized, condition_keys)
        
        comorbidity_score_normalized: C ∈ [0,1]
        condition_keys: List of personal condition_key values (for other scorers to reference)
        """
        print(f"\n=== DEBUG: ComorbidityFactorScorer.score (v0.2.0 normalized) ===")
        health_responses = survey_data.get("health", {})
        print(f"Health responses: {list(health_responses.keys())}")
        
        # Get personal chronic conditions
        have_chronic = self._get_response(health_responses, "havechronic")
        print(f"  have_chronic: {have_chronic}")
        
        personal_score = 0.0
        personal_condition_keys = []
        
        if have_chronic is not None:
            val = str(have_chronic).strip().lower()
            if val == "yes":
                # Get list of personal conditions from comorbidity question
                comorbidity_response = self._get_response(health_responses, "comorbidity")
                print(f"  comorbidity_response (raw): {comorbidity_response}")
                
                if comorbidity_response is not None:
                    # Coerce to list of condition keys
                    # Response may be:
                    # - Already a list (if coerced by utils._coerce_value)
                    # - A JSON array string "[1, 2, 3]"
                    # - A single numeric value
                    if isinstance(comorbidity_response, list):
                        personal_condition_keys = comorbidity_response
                    elif isinstance(comorbidity_response, str):
                        comorbidity_str = comorbidity_response.strip()
                        if comorbidity_str.startswith('[') and comorbidity_str.endswith(']'):
                            try:
                                personal_condition_keys = json.loads(comorbidity_str)
                            except json.JSONDecodeError as e:
                                print(f"  ERROR: Failed to parse comorbidity JSON: {e}")
                                personal_condition_keys = []
                        else:
                            try:
                                personal_condition_keys = [int(comorbidity_str)]
                            except (ValueError, TypeError) as e:
                                print(f"  ERROR: Failed to convert comorbidity to int: {e}")
                                personal_condition_keys = []
                    else:
                        try:
                            personal_condition_keys = [int(comorbidity_response)]
                        except (ValueError, TypeError) as e:
                            print(f"  ERROR: Failed to convert comorbidity to int: {e}")
                            personal_condition_keys = []
                    
                    print(f"  personal_condition_keys: {personal_condition_keys}")
                    
                    # Sum Charlson weights for personal conditions
                    for condition_key in personal_condition_keys:
                        try:
                            condition_key = int(condition_key)
                            weight = self.charlson_weights.get(condition_key, 0.0)
                            personal_score += weight
                            print(f"    condition_key={condition_key}, weight={weight}, running_total={personal_score}")
                        except (ValueError, TypeError) as e:
                            print(f"    ERROR: Failed to convert condition_key to int: {e}")
        
        # Get family history chronic conditions
        have_family_chronic = self._get_response(health_responses, "familyhistorychronic")
        print(f"  have_family_chronic: {have_family_chronic}")
        
        family_score = 0.0
        
        if have_family_chronic is not None:
            val = str(have_family_chronic).strip().lower()
            if val == "yes":
                # Get family history JSON
                family_history_response = self._get_response(health_responses, "familyhistory")
                print(f"  family_history_response (raw): {family_history_response}")
                
                if family_history_response is not None:
                    # Parse family history JSON: {relative_key: [condition_keys]}
                    family_history = self._parse_family_history(family_history_response)
                    print(f"  family_history (parsed): {family_history}")
                    
                    # For each relative, compute weighted sum
                    for relative_key, condition_keys in family_history.items():
                        try:
                            relative_key = int(relative_key)
                            relative_multiplier = self.relative_multipliers.get(relative_key, 0.15)
                            print(f"    relative_key={relative_key}, multiplier={relative_multiplier}")
                            
                            # Sum Charlson weights for this relative's conditions
                            relative_condition_score = 0.0
                            for condition_key in condition_keys:
                                try:
                                    condition_key = int(condition_key)
                                    weight = self.charlson_weights.get(condition_key, 0.0)
                                    relative_condition_score += weight
                                    print(f"      condition_key={condition_key}, weight={weight}, relative_total={relative_condition_score}")
                                except (ValueError, TypeError) as e:
                                    print(f"      ERROR: Failed to convert condition_key to int: {e}")
                            
                            # Apply relative multiplier
                            weighted_contribution = relative_condition_score * relative_multiplier
                            family_score += weighted_contribution
                            print(f"    relative_contribution: {relative_condition_score} * {relative_multiplier} = {weighted_contribution}, running_family_total={family_score}")
                        except (ValueError, TypeError) as e:
                            print(f"    ERROR: Failed to convert relative_key to int: {e}")
        
        # Total raw comorbidity score
        total_raw = personal_score + family_score
        print(f"Total raw comorbidity: {personal_score} (personal) + {family_score} (family) = {total_raw}")
        
        # Normalize to [0, 1]
        comorbidity_normalized = min(1.0, total_raw / self.C_MAX)
        print(f"Normalized comorbidity (C): {comorbidity_normalized:.4f} (= min(1, {total_raw:.2f} / {self.C_MAX}))")
        
        return (comorbidity_normalized, personal_condition_keys)
    
    def _parse_family_history(self, family_history_response: Any) -> Dict[int, list]:
        """
        Parse family history response to {relative_key: [condition_keys]} dict.
        
        Response may be:
        - Already a dict (if coerced by utils._coerce_value)
        - A JSON string "{\"1\": [2, 5], \"3\": [8]}"
        """
        if family_history_response is None:
            return {}
        
        # If already a dict, return as-is
        if isinstance(family_history_response, dict):
            # Ensure all keys are integers
            return {int(k): v for k, v in family_history_response.items()}
        
        # If string, try to parse as JSON
        if isinstance(family_history_response, str):
            history_str = family_history_response.strip()
            if history_str.startswith('{') and history_str.endswith('}'):
                try:
                    parsed = json.loads(history_str)
                    # Ensure all keys are integers
                    return {int(k): v for k, v in parsed.items()}
                except json.JSONDecodeError as e:
                    print(f"  ERROR: Failed to parse family history JSON: {e}")
                    return {}
        
        print(f"  ERROR: Unexpected family history response type: {type(family_history_response)}")
        return {}


class FamilyHistoryParser:
    """
    Helper class to parse and structure family history data.
    
    This is used by other scorers to check for specific conditions in family history.
    """
    
    def __init__(self, family_history: Dict[int, list], charlson_weights: Dict[int, float]):
        self.family_history = family_history
        self.charlson_weights = charlson_weights
    
    def has_condition(self, condition_key: int) -> bool:
        """Check if any relative has the given condition."""
        for relative_key, condition_keys in self.family_history.items():
            if condition_key in condition_keys:
                return True
        return False
    
    def has_condition_in_immediate_family(self, condition_key: int) -> bool:
        """Check if any immediate relative (parents, siblings, children) has the given condition."""
        immediate_relative_keys = {1, 2, 3, 4}  # Mother, Father, Sibling, Child
        for relative_key, condition_keys in self.family_history.items():
            if relative_key in immediate_relative_keys and condition_key in condition_keys:
                return True
        return False
    
    def get_relatives_with_condition(self, condition_key: int) -> list:
        """Return list of relative_keys who have the given condition."""
        relatives = []
        for relative_key, condition_keys in self.family_history.items():
            if condition_key in condition_keys:
                relatives.append(relative_key)
        return relatives
    
    def count_conditions_in_family(self) -> int:
        """Count total number of condition instances across all relatives."""
        total = 0
        for relative_key, condition_keys in self.family_history.items():
            total += len(condition_keys)
        return total
    
    def get_weighted_family_risk(self, relative_multipliers: Dict[int, float]) -> float:
        """
        Calculate weighted family risk score.
        
        For each relative, sum Charlson weights of their conditions and multiply by relative multiplier.
        """
        total_risk = 0.0
        for relative_key, condition_keys in self.family_history.items():
            relative_multiplier = relative_multipliers.get(relative_key, 0.15)
            relative_condition_score = 0.0
            for condition_key in condition_keys:
                weight = self.charlson_weights.get(condition_key, 0.0)
                relative_condition_score += weight
            weighted_contribution = relative_condition_score * relative_multiplier
            total_risk += weighted_contribution
        return total_risk


# Charlson weight mappings (reference)
# These should be loaded from database dim_comorbidity table
# Example weights based on standard Charlson Index:

CHARLSON_WEIGHTS_REFERENCE = {
    # Weight = 1
    # 'Myocardial infarction': 1,
    # 'Congestive heart failure': 1,
    # 'Peripheral vascular disease': 1,
    # 'Cerebrovascular disease': 1,
    # 'Dementia': 1,
    # 'Chronic pulmonary disease': 1,
    # 'Connective tissue disease': 1,
    # 'Ulcer disease': 1,
    # 'Mild liver disease': 1,
    # 'Diabetes': 1,
    
    # Weight = 2
    # 'Hemiplegia': 2,
    # 'Moderate or severe renal disease': 2,
    # 'Diabetes with end organ damage': 2,
    # 'Any tumor': 2,
    # 'Leukemia': 2,
    # 'Lymphoma': 2,
    
    # Weight = 3
    # 'Moderate or severe liver disease': 3,
    
    # Weight = 6
    # 'Metastatic solid tumor': 6,
    # 'AIDS': 6,
}
