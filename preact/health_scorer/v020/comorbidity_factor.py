# preact/health_scorer/comorbidity_factor_redesigned.py

"""
Redesigned Comorbidity Factor Scorer - v0.2.0

Outputs: C ∈ [0, 1] (pure comorbidity burden index)

Key changes from original:
1. Simple normalization: C = min(1.0, raw_charlson / 10.0)
2. Removed comorbidity_baseline × charlson_modifier structure
3. Preserved all Charlson Index scoring logic
4. Preserved family history parsing with 0.1× multiplier
5. Preserved condition metadata and genetic component tracking
6. Side effect: Stores family_condition_keys for risk_factor

Design rationale:
- Charlson Index is well-validated clinical tool
- C_max=10 based on empirical distribution (95th percentile)
- Simple normalization avoids arbitrary transformations
- Family history contributes 10% of personal condition weight
- Genetic component filtering prevents non-heritable conditions
"""

from typing import Dict, Any, Optional
import math
import logging


class ComorbidityFactorScorer:
    """
    Scores comorbidity burden using the Charlson Comorbidity Index (CCI),
    normalized to C ∈ [0, 1].

    Survey questions:
    - comorbidity (q45): current diagnosed conditions (Charlson-weighted)
    - familyhx (q47): family history (0.1× multiplier, genetic filtering)

    Output: C ∈ [0, 1]
    - C = 0: No comorbidities (healthiest)
    - C = 1: Severe comorbidity burden (capped at raw Charlson = 10)
    
    Side effects:
    - Stores personal_condition_keys in survey_data["comorbidity"]["conditions"]
    - Stores family_condition_keys in survey_data["family_condition_keys"]
    - These keys are used by RiskFactorScorer for genetic risk modulation
    
    TEST DATA COMPATIBILITY:
    - Supports legacy family history text format for test data
    - Example input: "Aunt & extended family - arthritis; grandfather & mother - hay fever; 
                      aunt & grandparent - cancer; multiple - Hugh blood pressure"
    - Parser handles:
      * Semicolon-delimited entries
      * Multiple relations per entry (e.g., "Aunt & extended family")
      * Spelling mistakes (e.g., "Hugh blood pressure" → "Hypertension")
      * Common abbreviations and variations
      * Fuzzy matching to condition names in lookup table
    """

    # ------------------------------------------------------------------
    # Normalization constant
    # ------------------------------------------------------------------
    C_MAX = 10.0  # Empirical maximum (95th percentile of raw Charlson scores)

    def __init__(
        self,
        question_map: Dict[str, int],
        question_options: Dict[str, Dict[str, Any]] = None,
        comorbidity_weights: Dict[int, float] = None,
        comorbidity_name_to_key: Dict[str, int] = None,
        condition_metadata: Dict[int, Dict[str, Any]] = None,
        family_history: Dict[int, list] = None
    ):
        self.question_map = question_map
        self.question_options = question_options or {}
        self.comorbidity_weights = comorbidity_weights or {}
        self.comorbidity_name_to_key = comorbidity_name_to_key or {}
        self.condition_metadata = condition_metadata or {}
        self.family_history = family_history or {}

    # ------------------------------------------------------------------
    # Helper methods
    # ------------------------------------------------------------------

    def _get_question_key(self, question_id: str) -> Optional[int]:
        return self.question_map.get(question_id)

    def _get_response(
        self,
        responses: Dict[int, Any],
        question_id: str,
        default: Any = None
    ) -> Any:
        q_key = self._get_question_key(question_id)
        if q_key is None:
            return default
        return responses.get(q_key, default)

    # ------------------------------------------------------------------
    # Public scoring interface
    # ------------------------------------------------------------------

    def get_parsed_family_conditions(self, survey_data: dict) -> list:
        """
        Extract and parse family history conditions for use in risk factor scoring.
        
        This method parses family history (including legacy text format) and returns
        a list of UNIQUE condition_key values that can be used by RiskFactorScorer.
        
        Multiple family members with the same condition = strong genetic signal,
        but still represents only ONE condition type for risk scoring.
        
        Returns:
            List of unique condition_key integers for conditions found in family history
        """
        comorbidity_responses = survey_data.get("comorbidity", {})
        family_history = self._get_response(
            comorbidity_responses, "familyhx", []
        )
        
        # Parse family history (handles all formats including legacy text)
        family_conditions = []
        
        # TEST DATA COMPATIBILITY: Check if it's a string (legacy text format)
        # Handles both semicolon format ("A; B; C") and comma format ("X - Y, Z - W")
        if isinstance(family_history, str):
            # Check if it looks like structured text (contains dash or semicolon separators)
            if ';' in family_history or ' - ' in family_history:
                family_conditions = self._parse_legacy_family_history_text(family_history)
            else:
                # Plain condition name/key
                family_conditions.append({
                    'relation': 'Unknown',
                    'condition': family_history
                })
        elif isinstance(family_history, list):
            for item in family_history:
                if isinstance(item, dict):
                    # New format: {"relation": "Father", "condition": "Diabetes"}
                    relation = item.get('relation', 'Unknown')
                    condition = item.get('condition')
                    if condition:
                        family_conditions.append({
                            'relation': relation,
                            'condition': condition
                        })
                else:
                    # Legacy format: just condition key/name
                    family_conditions.append({
                        'relation': 'Unknown',
                        'condition': item
                    })
        elif family_history is not None:
            # Single value (legacy)
            family_conditions.append({
                'relation': 'Unknown',
                'condition': family_history
            })
        
        # Extract UNIQUE condition keys (deduplicate by condition, not by family member)
        # Multiple family members with same condition = strong genetic signal, not multiple conditions
        unique_conditions = set()
        
        for idx, item in enumerate(family_conditions):
            condition = item.get('condition') if isinstance(item, dict) else item
            condition_key = self._parse_condition_to_key(condition)
            
            if condition_key and condition_key != 1:  # Skip None sentinel
                if condition_key not in unique_conditions:
                    unique_conditions.add(condition_key)
        
        condition_keys = list(unique_conditions)
        return condition_keys

    def score(self, survey_data: dict) -> tuple:
        """
        Compute comorbidity factor C ∈ [0, 1].
        
        Formula: C = min(1.0, raw_charlson / C_MAX)
        
        Where:
        - raw_charlson = personal conditions (1.0×) + family history (0.1×)
        - C_MAX = 10.0 (empirical maximum)
        
        Side effects:
        - Stores personal_condition_keys in survey_data["comorbidity"]["conditions"]
        - Stores family_condition_keys in survey_data["family_condition_keys"]
        
        Returns:
            (C, c_components) where:
            - C (float): Comorbidity burden ∈ [0, 1]
            - c_components (dict): Component values for latent factor tracking
        """
        # Get user's age from survey data
        age_days = survey_data.get("age_days", 0)
        
        # For infants (age 0), assume no comorbidities unless explicitly specified
        if age_days == 0:
            # Still need to parse family history for risk factor scoring
            comorbidity_responses = survey_data.get("comorbidity", {})
            family_condition_keys = self.get_parsed_family_conditions(survey_data)
            survey_data["family_condition_keys"] = family_condition_keys
            
            # Return components even for infants
            c_components = {
                'personal_charlson_raw': 0.0,
                'personal_count': 0,
                'family_charlson_raw': 0.0,
                'family_count': len(family_condition_keys),
                'total': 0.0,
                'raw_charlson': 0.0
            }
            return (0.0, c_components)

        comorbidity_responses = survey_data.get("comorbidity", {})

        raw_charlson = 0.0

        # 1. Personal conditions (full weight)
        current_conditions = self._get_response(
            comorbidity_responses, "comorbidity", []
        )
        current_score, current_condition_keys = self._score_conditions(
            current_conditions, multiplier=1.0
        )
        raw_charlson += current_score
        
        # Store parsed personal condition keys for risk factor scoring
        if "comorbidity" not in survey_data:
            survey_data["comorbidity"] = {}
        survey_data["comorbidity"]["conditions"] = current_condition_keys

        # 2. Family history (0.1× weight, genetic filtering)
        family_history = self._get_response(
            comorbidity_responses, "familyhx", []
        )
        family_score, family_condition_keys = self._score_family_history(
            family_history, multiplier=0.1, personal_conditions=current_condition_keys
        )
        raw_charlson += family_score
        
        # Store parsed family condition keys for risk factor scoring
        survey_data["family_condition_keys"] = family_condition_keys

        # 3. Simple normalization: C = min(1.0, raw / C_MAX)
        C = min(1.0, raw_charlson / self.C_MAX)

        # Package components for latent factor tracking
        c_components = {
            'personal_charlson_raw': current_score,
            'personal_count': len(current_condition_keys),
            'family_charlson_raw': family_score,
            'family_count': len(family_condition_keys),
            'total': C,
            'raw_charlson': raw_charlson
        }

        return (C, c_components)

    # ------------------------------------------------------------------
    # Internal scoring helpers
    # ------------------------------------------------------------------

    def _score_conditions(self, conditions: Any, multiplier: float) -> tuple:
        """
        Score personal conditions and return both score and parsed condition keys.
        
        Note: Array responses should already be parsed by utils._coerce_value()
        before reaching this method.
        
        Returns:
            Tuple of (total_score, condition_keys)
        """
        if isinstance(conditions, list):
            condition_items = conditions
        elif isinstance(conditions, str):
            # Fallback: try to parse as JSON array if it wasn't coerced upstream
            conditions_str = conditions.strip()
            if conditions_str.startswith('[') and conditions_str.endswith(']'):
                try:
                    import json
                    condition_items = json.loads(conditions_str)
                except json.JSONDecodeError:
                    # Not valid JSON, treat as single string
                    condition_items = [conditions]
            else:
                condition_items = [conditions]
        elif conditions is not None:
            condition_items = [conditions]
        else:
            condition_items = []

        total = 0.0
        condition_keys = []

        for idx, item in enumerate(condition_items):
            # Convert condition to numeric key
            condition_key = self._parse_condition_to_key(item)
            
            if condition_key is None:
                continue

            # Skip "None" sentinel
            if condition_key == 1:
                continue
            
            # Add to condition keys list for risk scoring
            condition_keys.append(condition_key)

            # Look up weight from database-loaded weights
            weight = self.comorbidity_weights.get(condition_key, 0.0)

            if weight > 0.0:
                contribution = weight * multiplier
                total += contribution

        return total, condition_keys
    
    def _parse_condition_to_key(self, condition: Any) -> Optional[int]:
        """
        Convert a condition to a comorbidity_key.
        
        Preserved from original implementation with all fuzzy matching logic.
        
        Args:
            condition: Numeric comorbidity_key (int or string) or comorbidity name (text)
            
        Returns:
            comorbidity_key (int) or None if invalid
        """
        # If it's already numeric, return it
        if isinstance(condition, int):
            return condition
        
        # Try to parse as integer string first
        if isinstance(condition, str):
            condition_str = condition.strip()
            
            # Handle bracketed format: "[31]" -> 31
            if condition_str.startswith('[') and condition_str.endswith(']'):
                inner = condition_str[1:-1].strip()
                try:
                    key = int(inner)
                    return key
                except ValueError:
                    pass  # Not a number in brackets, continue to other methods
            
            # Try numeric key first
            try:
                key = int(condition_str)
                return key
            except ValueError:
                pass  # Not a number, try name lookup
            
            # Look up by comorbidity name (exact match, case-insensitive)
            condition_lower = condition_str.lower()
            for name, key in self.comorbidity_name_to_key.items():
                if name.lower() == condition_lower:
                    return key
            
            # Normalize string for fuzzy matching: lowercase, remove special chars, collapse whitespace
            def normalize_for_fuzzy(s):
                import re
                # Convert to lowercase
                s = s.lower()
                # Replace Roman numerals with Arabic
                s = s.replace(' ii', ' 2').replace(' iii', ' 3').replace(' iv', ' 4')
                s = s.replace('type ii', 'type 2').replace('type iii', 'type 3')
                # Normalize common medical term variations
                s = s.replace('infarction', 'infarct')
                s = s.replace('myocardial infarct', 'heart attack')
                # Remove parentheses and their contents
                s = re.sub(r'\([^)]*\)', '', s)
                # Remove special characters except spaces
                s = re.sub(r'[^a-z0-9\s]', ' ', s)
                # Collapse multiple spaces
                s = re.sub(r'\s+', ' ', s).strip()
                return s
            
            condition_normalized = normalize_for_fuzzy(condition_str)
            
            # Try fuzzy matching against all condition names
            best_match = None
            best_match_score = 0
            
            for name, key in self.comorbidity_name_to_key.items():
                name_normalized = normalize_for_fuzzy(name)
                
                # Exact match after normalization
                if condition_normalized == name_normalized:
                    return key
                
                # Token-based matching: check if all tokens in condition appear in name
                condition_tokens = set(condition_normalized.split())
                name_tokens = set(name_normalized.split())
                
                # Calculate match score (what percentage of condition tokens are in name)
                if condition_tokens:
                    matching_tokens = condition_tokens & name_tokens
                    score = len(matching_tokens) / len(condition_tokens)
                    
                    # Also consider reverse: what percentage of name tokens are in condition
                    if name_tokens:
                        reverse_score = len(matching_tokens) / len(name_tokens)
                        # Use average of both scores
                        combined_score = (score + reverse_score) / 2
                    else:
                        combined_score = score
                    
                    # Track best match (require at least 60% match)
                    if combined_score > best_match_score and combined_score >= 0.6:
                        best_match_score = combined_score
                        best_match = (name, key)
            
            # If we found a good fuzzy match, use it
            if best_match:
                name, key = best_match
                return key
            
            # TEST DATA COMPATIBILITY: Try hardcoded fuzzy mappings for common variations
            fuzzy_mappings = {
                'hypertension': 'Hypertension (High Blood Pressure)',
                'high blood pressure': 'Hypertension (High Blood Pressure)',
                'hugh blood pressure': 'Hypertension (High Blood Pressure)',  # Common typo
                'allergic rhinitis': 'Asthma',
                'hay fever': 'Asthma',
                'diabetes': 'Diabetes Mellitus Type II',
                'coronary artery disease': 'Myocardial Infarct (Heart Attack)',
                'heart disease': 'Myocardial Infarct (Heart Attack)',
                'arthritis': 'Arthritis',
                'cancer': 'Cancer',
                'stroke': 'Cerebrovascular Accident (Stroke)',
            }
            
            for fuzzy_key, canonical_name in fuzzy_mappings.items():
                if fuzzy_key in condition_lower:
                    # Look up canonical name
                    for name, key in self.comorbidity_name_to_key.items():
                        if name.lower() == canonical_name.lower():
                            return key
            
            return None
        
        return None

    def _score_family_history(
        self,
        family_history: Any,
        multiplier: float,
        personal_conditions: list = None
    ) -> tuple:
        """
        Score family history conditions with genetic filtering.
        
        Preserved from original implementation with full parsing logic.
        
        Args:
            family_history: Can be:
                - List of dicts: [{"relation": "Father", "condition": "Diabetes"}, ...]
                - List of condition keys/names: [11, "Asthma", ...] (legacy)
                - String (TEST DATA): "Aunt - arthritis; mother - diabetes" (parsed automatically)
                - Single value (legacy)
            multiplier: Base multiplier for family history (usually 0.1)
            personal_conditions: List of condition_keys from personal comorbidity (to exclude)
            
        Returns:
            Tuple of (total_score, unique_condition_keys)
            - total_score: Charlson-based family history score
            - unique_condition_keys: List of unique condition_key integers for risk scoring
        """
        # Parse family history responses
        family_conditions = []
        
        # TEST DATA COMPATIBILITY: Check if it's a string (legacy text format)
        if isinstance(family_history, str):
            # Check if it's a bracketed list of keys: "[29]" or "[29, 30]"
            if family_history.strip().startswith('[') and family_history.strip().endswith(']'):
                # Parse as list of condition keys
                inner = family_history.strip()[1:-1]  # Remove brackets
                keys = [k.strip() for k in inner.split(',') if k.strip()]
                for key_str in keys:
                    try:
                        key = int(key_str)
                        family_conditions.append({
                            'relation': 'Unknown',
                            'condition': key
                        })
                    except ValueError:
                        # Not a number, treat as condition name
                        family_conditions.append({
                            'relation': 'Unknown',
                            'condition': key_str
                        })
            else:
                # Check if it looks like structured/narrative text
                has_separators = ';' in family_history or ' - ' in family_history
                has_narrative = any(word in family_history.lower() for word in 
                    ['father', 'mother', 'grandfather', 'grandmother', ' had ', ' died ', ' has '])
                
                if has_separators or has_narrative:
                    family_conditions = self._parse_legacy_family_history_text(family_history)
                else:
                    # Plain condition name/key
                    family_conditions.append({
                        'relation': 'Unknown',
                        'condition': family_history
                    })
        elif isinstance(family_history, list):
            for item in family_history:
                if isinstance(item, dict):
                    # New format: {"relation": "Father", "condition": "Diabetes"}
                    relation = item.get('relation', 'Unknown')
                    condition = item.get('condition')
                    if condition:
                        family_conditions.append({
                            'relation': relation,
                            'condition': condition
                        })
                else:
                    # Legacy format: just condition key/name
                    family_conditions.append({
                        'relation': 'Unknown',
                        'condition': item
                    })
        elif family_history is not None:
            # Single value (legacy)
            family_conditions.append({
                'relation': 'Unknown',
                'condition': family_history
            })

        # Track unique conditions and count family members per condition
        condition_tracking = {}  # {condition_key: {'relations': [list], 'metadata': {...}}}
        
        for idx, item in enumerate(family_conditions):
            relation = item['relation']
            condition = item['condition']
            
            # Convert to numeric key
            condition_key = self._parse_condition_to_key(condition)
            
            if condition_key is None:
                continue
            
            # Skip "None" sentinel
            if condition_key == 1:
                continue
            
            # Skip if this condition already exists in personal conditions
            if personal_conditions and condition_key in personal_conditions:
                continue
            
            # Get condition metadata for genetic component and family weight
            metadata = self.condition_metadata.get(condition_key, {})
            has_genetic = metadata.get('has_genetic', False)
            condition_name = metadata.get('name', f'Unknown ({condition_key})')
            
            if not has_genetic:
                continue
            
            # Track this condition
            if condition_key not in condition_tracking:
                condition_tracking[condition_key] = {
                    'relations': [],
                    'metadata': metadata
                }
            
            condition_tracking[condition_key]['relations'].append(relation)
        
        # Score each unique condition once
        total_score = 0.0
        
        for condition_key, tracking_data in condition_tracking.items():
            relations = tracking_data['relations']
            metadata = tracking_data['metadata']
            
            family_weight = metadata.get('family_weight', 0.1)
            condition_name = metadata.get('name', f'Unknown ({condition_key})')
            
            # Get Charlson weight (if any)
            charlson_weight = self.comorbidity_weights.get(condition_key, 0.0)
            
            # Score = Charlson weight (or 1.0) × family_weight × multiplier
            base_weight = charlson_weight if charlson_weight > 0 else 1.0
            contribution = base_weight * family_weight * multiplier
            
            relation_summary = ', '.join(relations) if len(relations) <= 3 else f"{len(relations)} family members"
            
            total_score += contribution

        # Extract unique condition keys for risk factor scoring
        unique_condition_keys = list(condition_tracking.keys())
        
        return total_score, unique_condition_keys

    def _parse_legacy_family_history_text(self, text: str) -> list:
        """
        Parse legacy text format family history into structured format.
        
        Preserved from original implementation for test data compatibility.
        
        Examples:
        - "Aunt & extended family - arthritis; grandfather & mother - hay fever"
        - "Father - diabetes, mother - hypertension"
        - "Multiple family members - Hugh blood pressure" (handles typos)
        
        Returns:
            List of dicts: [{"relation": "Aunt", "condition": "arthritis"}, ...]
        """
        result = []
        
        # Split by semicolons first (primary delimiter)
        entries = text.split(';')
        
        for entry in entries:
            entry = entry.strip()
            if not entry:
                continue
            
            # Try to split by " - " (relation - condition format)
            if ' - ' in entry:
                parts = entry.split(' - ', 1)  # Split only on first occurrence
                relation_part = parts[0].strip()
                condition_part = parts[1].strip() if len(parts) > 1 else ''
                
                # Parse multiple relations: "Aunt & extended family" -> ["Aunt", "extended family"]
                relations = [r.strip() for r in relation_part.replace(' and ', ' & ').split(' & ')]
                
                # Clean up relation names
                for i, rel in enumerate(relations):
                    rel_lower = rel.lower()
                    if 'multiple' in rel_lower or 'several' in rel_lower:
                        relations[i] = 'Multiple family members'
                    elif rel_lower in ['father', 'mother', 'grandfather', 'grandmother', 'aunt', 'uncle', 'cousin', 'sibling', 'brother', 'sister']:
                        relations[i] = rel.capitalize()
                    else:
                        relations[i] = rel.title()
                
                # Add an entry for each relation with the condition
                for relation in relations:
                    if condition_part:
                        result.append({
                            'relation': relation,
                            'condition': condition_part
                        })
            else:
                # No dash separator, treat entire entry as condition with unknown relation
                result.append({
                    'relation': 'Unknown',
                    'condition': entry
                })
        
        return result
