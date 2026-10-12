# preact/health_scorer/comorbidity_factor.py

from typing import Dict, Any, Optional
import math

import logging

logger = logging.getLogger(__name__)


class ComorbidityFactorScorer:
    """
    Scores comorbidity burden using the Charlson Comorbidity Index (CCI),
    then derives a bounded baseline and modifier suitable for use in
    consumer health scoring equations.

    Survey questions:
    - comorbidity (q45): current diagnosed conditions (Charlson-weighted)
    - familyhx (q47): family history (light signal only)

    Design principles:
    - Charlson points are preserved as a raw clinical signal
    - A baseline penalty is applied once any comorbidity exists
    - A bounded, nonlinear modifier constrains health potential
    - No raw Charlson points are injected directly into geometry
    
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
    # Evidence-based comorbidity model parameters
    # ------------------------------------------------------------------
    CHARLSON_MAX = 6              # Cap for normalization
    COMORBIDITY_BASELINE_B = 0.15 # First-diagnosis impact
    CHARLSON_GAMMA = 0.35         # Maximum proportional penalty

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
        logger.debug("\n=== DEBUG: Extracting family history conditions for risk scoring ===")
        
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
                logger.debug(f"      [DEBUG] Parsing legacy text format for risk scoring...")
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
                    logger.debug(f"      [DEBUG] Extracted unique family condition key: {condition_key}")
                else:
                    logger.debug(f"      [DEBUG] Skipped duplicate condition key: {condition_key} (already counted)")
        
        condition_keys = list(unique_conditions)
        logger.debug(f"      [DEBUG] Total UNIQUE family condition keys for risk scoring: {len(condition_keys)}")
        return condition_keys

    def score(self, survey_data: dict) -> float:
        """
        Compute comorbidity contribution for use in k.
        
        Side effect: Stores parsed family history conditions in survey_data["family_condition_keys"]
        for use by RiskFactorScorer.

        Returns:
            comorbidity_factor (float)
            = comorbidity_baseline × charlson_modifier
        """
        logger.debug("\n=== DEBUG: ComorbidityFactorScorer.score ===")

        # Get user's age from survey data
        age_days = survey_data.get("age_days", 0)
        
        # For infants (age 0), assume no comorbidities unless explicitly specified
        # This is for simplicity since infants typically don't have chronic health conditions
        if age_days == 0:
            logger.debug(f"      [DEBUG] Age is 0 days (infant) - skipping comorbidity assessment")
            # Still need to parse family history for risk factor scoring
            comorbidity_responses = survey_data.get("comorbidity", {})
            family_condition_keys = self.get_parsed_family_conditions(survey_data)
            survey_data["family_condition_keys"] = family_condition_keys
            logger.debug(f"      [DEBUG] Stored {len(family_condition_keys)} family condition keys in survey_data")
            logger.debug(f"\n✓ Comorbidity factor for age 0: 0.0 (no chronic conditions assumed)")
            return 0.0

        comorbidity_responses = survey_data.get("comorbidity", {})

        total_charlson = 0.0

        # Current conditions
        current_conditions = self._get_response(
            comorbidity_responses, "comorbidity", []
        )
        current_score, current_condition_keys = self._score_conditions(
            current_conditions, multiplier=1.0
        )
        total_charlson += current_score
        
        # Store parsed personal condition keys for risk factor scoring
        if "comorbidity" not in survey_data:
            survey_data["comorbidity"] = {}
        survey_data["comorbidity"]["conditions"] = current_condition_keys
        logger.debug(f"      [DEBUG] Stored {len(current_condition_keys)} personal condition keys in survey_data")

        # Family history
        family_history = self._get_response(
            comorbidity_responses, "familyhx", []
        )
        # Score family history and get parsed condition keys in one pass
        # Pass personal conditions so they can be excluded (personal overrides family history)
        family_score, family_condition_keys = self._score_family_history(
            family_history, multiplier=0.1, personal_conditions=current_condition_keys
        )
        total_charlson += family_score
        
        # IMPORTANT: Store parsed family condition keys for risk factor scoring
        # RiskFactorScorer will use these to calculate family history risk contributions
        # These keys were already parsed during _score_family_history, no re-parsing needed
        survey_data["family_condition_keys"] = family_condition_keys
        logger.debug(f"      [DEBUG] Stored {len(family_condition_keys)} family condition keys in survey_data")

        logger.debug(f"\n✓ Total raw Charlson points: {total_charlson}")

        # Baseline
        comorbidity_baseline = (
            self.COMORBIDITY_BASELINE_B
            if total_charlson > 0 else 0.0
        )

        # Modifier
        capped = min(total_charlson, self.CHARLSON_MAX)
        if capped > 0:
            normalized = math.log1p(capped) / math.log1p(self.CHARLSON_MAX)
        else:
            normalized = 0.0

        charlson_modifier = 1.0 - (self.CHARLSON_GAMMA * normalized)
        charlson_modifier = max(
            charlson_modifier,
            1.0 - self.CHARLSON_GAMMA
        )

        comorbidity_factor = comorbidity_baseline * charlson_modifier

        logger.debug("\nDerived comorbidity term:")
        logger.debug(f"  Baseline (B): {comorbidity_baseline}")
        logger.debug(f"  Modifier: {charlson_modifier}")
        logger.debug(f"  Final comorbidity_factor: {comorbidity_factor}")

        return comorbidity_factor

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
        logger.debug(
            f"      _score_conditions: input={conditions}, "
            f"type={type(conditions)}, multiplier={multiplier}"
        )

        if isinstance(conditions, list):
            condition_items = conditions
        elif isinstance(conditions, str):
            # Fallback: try to parse as JSON array if it wasn't coerced upstream
            conditions_str = conditions.strip()
            if conditions_str.startswith('[') and conditions_str.endswith(']'):
                try:
                    import json
                    condition_items = json.loads(conditions_str)
                    logger.debug(f"      [DEBUG] Fallback parsed JSON string to list: {condition_items}")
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
                logger.debug(
                    f"        condition #{idx+1}: "
                    f"invalid value '{item}' (could not parse to key)"
                )
                continue

            # Skip "None" sentinel
            if condition_key == 1:
                logger.debug(
                    f"        condition #{idx+1}: "
                    f"key={condition_key} (None) skipped"
                )
                continue
            
            # Add to condition keys list for risk scoring
            condition_keys.append(condition_key)

            # Look up weight from database-loaded weights
            weight = self.comorbidity_weights.get(condition_key, 0.0)

            if weight == 0.0:
                logger.debug(
                    f"        condition #{idx+1}: "
                    f"key={condition_key}, "
                    f"not in Charlson Index (weight=0)"
                )
            else:
                contribution = weight * multiplier
                logger.debug(
                    f"        condition #{idx+1}: "
                    f"key={condition_key}, "
                    f"weight={weight}, "
                    f"contribution={contribution}"
                )
                total += contribution

        logger.debug(f"      _score_conditions total: {total}, parsed {len(condition_keys)} condition keys")
        return total, condition_keys
    
    def _parse_condition_to_key(self, condition: Any) -> Optional[int]:
        """
        Convert a condition to a comorbidity_key.
        
        Args:
            condition: Numeric comorbidity_key (int or string) or comorbidity name (text)
            
        Returns:
            comorbidity_key (int) or None if invalid
        """
        # If it's already numeric, return it
        if isinstance(condition, int):
            logger.debug(f"        [DEBUG] Parsed condition as integer key: {condition}")
            return condition
        
        # Try to parse as integer string first
        if isinstance(condition, str):
            condition_str = condition.strip()
            
            # Handle bracketed format: "[31]" -> 31
            if condition_str.startswith('[') and condition_str.endswith(']'):
                inner = condition_str[1:-1].strip()
                try:
                    key = int(inner)
                    logger.debug(f"        [DEBUG] Parsed bracketed string '{condition_str}' as key: {key}")
                    return key
                except ValueError:
                    pass  # Not a number in brackets, continue to other methods
            
            # Try numeric key first
            try:
                key = int(condition_str)
                logger.debug(f"        [DEBUG] Parsed condition string '{condition_str}' as key: {key}")
                return key
            except ValueError:
                pass  # Not a number, try name lookup
            
            # Look up by comorbidity name (exact match, case-insensitive)
            condition_lower = condition_str.lower()
            for name, key in self.comorbidity_name_to_key.items():
                if name.lower() == condition_lower:
                    logger.debug(f"        [DEBUG] Looked up condition name '{condition_str}' -> key={key}")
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
            logger.debug(f"        [DEBUG] Normalized '{condition_str}' -> '{condition_normalized}'")
            
            # Try fuzzy matching against all condition names
            best_match = None
            best_match_score = 0
            
            for name, key in self.comorbidity_name_to_key.items():
                name_normalized = normalize_for_fuzzy(name)
                
                # Exact match after normalization
                if condition_normalized == name_normalized:
                    logger.debug(f"        [DEBUG] Fuzzy exact match '{condition_str}' -> '{name}' -> key={key}")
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
                logger.debug(f"        [DEBUG] Fuzzy token match '{condition_str}' -> '{name}' (score={best_match_score:.2f}) -> key={key}")
                return key
            
            # TEST DATA COMPATIBILITY: Try hardcoded fuzzy mappings for common variations
            fuzzy_mappings = {
                'hypertension': 'Hypertension (High Blood Pressure)',
                'allergic rhinitis': 'Asthma',  # Closest match in our system
                'diabetes': 'Diabetes Mellitus Type II',  # Most common type
                'coronary artery disease': 'Myocardial Infarct (Heart Attack)',
                'heart attack': 'Myocardial Infarct (Heart Attack)',
                'myocardial infarction': 'Myocardial Infarct (Heart Attack)',
                'myocardial infarct': 'Myocardial Infarct (Heart Attack)',
                'cerebrovascular disease': 'Cerebral Vascular Accident',
                'hyperlipidemia': 'Hyperlipidemia (High Cholesterol)',
                'malignant neoplasm': 'Malignant Tumor',
                'neoplasm': 'Tumor',
                'cancer': 'Malignant Tumor',
                'prostate cancer': 'Malignant Tumor',
                'prostrate cancer': 'Malignant Tumor',
                'rheumatoid arthritis': 'Rheumatic Disease',
            }
            
            if condition_lower in fuzzy_mappings:
                mapped_name = fuzzy_mappings[condition_lower]
                if mapped_name in self.comorbidity_name_to_key:
                    key = self.comorbidity_name_to_key[mapped_name]
                    logger.debug(f"        [DEBUG] Hardcoded mapping '{condition_str}' -> '{mapped_name}' -> key={key}")
                    return key
            
            # Try partial matching as last resort (for test data variations)
            for name, key in self.comorbidity_name_to_key.items():
                name_lower = name.lower()
                # Check if the condition is a substring of a known condition name
                if condition_lower in name_lower or name_lower in condition_lower:
                    logger.debug(f"        [DEBUG] Partial matched '{condition_str}' to '{name}' -> key={key}")
                    return key
            
            # If not found, log warning
            logger.warning(f"        ⚠️  Cannot parse '{condition}' as comorbidity_key or name")
            return None
        
        logger.warning(f"        ⚠️  Unexpected condition type: {type(condition)}")
        return None

    def _parse_legacy_family_history_text(self, text: str) -> list:
        """
        Parse legacy/test data family history text format.
        
        TEST DATA FORMAT:
        "Aunt & extended family - arthritis; grandfather & mother - hay fever; 
         aunt & grandparent - cancer; multiple - Hugh blood pressure"
        
        Handles:
        - Semicolon-delimited entries
        - Multiple relations per entry (separated by &, 'and', commas)
        - Spelling mistakes and variations
        - Various separators (-, —, :)
        - Narrative format: "X had Y, Z died from W"
        
        Returns:
            List of dicts: [{"relation": "Aunt", "condition": "Arthritis"}, ...]
        """
        logger.debug(f"        [DEBUG] _parse_legacy_family_history_text called with: '{text}'")
        
        if not text or not isinstance(text, str):
            logger.debug(f"        [DEBUG] Empty or non-string input, returning []")
            return []
        
        # Common spelling corrections for conditions
        condition_corrections = {
            'hugh blood pressure': 'hypertension',
            'high blood pressure': 'hypertension',
            'hbp': 'hypertension',
            'high bp': 'hypertension',
            'hay fever': 'allergic rhinitis',
            'hayfever': 'allergic rhinitis',
            'sugar': 'diabetes',
            'diabetis': 'diabetes',
            'diabetese': 'diabetes',
            'diabetes (type ii)': 'diabetes mellitus type 2',
            'diabetes type ii': 'diabetes mellitus type 2',
            'type ii diabetes': 'diabetes mellitus type 2',
            'type 2 diabetes': 'diabetes mellitus type 2',
            'heart disease': 'coronary artery disease',
            'heart attack': 'myocardial infarction',
            'heart attack mid 40s': 'myocardial infarction',
            'stroke': 'cerebrovascular disease',
            'non fatal stroke': 'cerebrovascular disease',
            'tia': 'transient ischemic attack',
            'mini stroke': 'transient ischemic attack',
            'high cholesterol': 'hyperlipidemia',
            'cholesterol': 'hyperlipidemia',
            'cv disease': 'cardiovascular disease',
            'cv': 'cardiovascular disease',
            'cvd': 'cardiovascular disease',
            'cardiovascular': 'cardiovascular disease',
            'asthma': 'asthma',
            'cancer': 'malignant neoplasm',
            'cancer of the womb': 'malignant neoplasm',
            'cancer womb': 'malignant neoplasm',
            'womb cancer': 'malignant neoplasm',
            'uterine cancer': 'malignant neoplasm',
            'prostrate cancer': 'prostate cancer',
            'prostate cancer': 'prostate cancer',
            'arthritis': 'rheumatoid arthritis',
        }
        
        # Relation normalization
        relation_mapping = {
            'mother': 'Mother',
            'maternal': 'Mother',
            'father': 'Father',
            'fraternal': 'Father',
            'paternal': 'Father',
            'brother': 'Brother',
            'sister': 'Sister',
            'son': 'Son',
            'daughter': 'Daughter',
            'grandfather': 'Grandfather',
            'grandmother': 'Grandmother',
            'maternal grandfather': 'Grandfather',
            'paternal grandfather': 'Grandfather',
            'maternal grandmother': 'Grandmother',
            'paternal grandmother': 'Grandmother',
            'grandparent': 'Grandparent',
            'aunt': 'Aunt',
            'uncle': 'Uncle',
            'cousin': 'Cousin',
            'multiple': 'Multiple relatives',
            'extended family': 'Extended family',
            'parents': 'Parents',
            'siblings': 'Siblings',
            'parents/siblings': 'Parents/Siblings',
        }
        
        results = []
        
        # Check if this looks like natural language narrative
        # e.g., "Maternal Grandfather had a non fatal stroke, paternal grandmother died from cancer"
        has_relation_words = any(rel in text.lower() for rel in relation_mapping.keys())
        has_narrative_markers = any(marker in text.lower() for marker in [' had ', ' died from ', ' suffered from ', ' has '])
        
        logger.debug(f"        [DEBUG] Narrative detection: has_relation_words={has_relation_words}, has_narrative_markers={has_narrative_markers}")
        
        if has_relation_words and has_narrative_markers:
            logger.debug(f"        [DEBUG] Detected narrative format, using NLP-style parsing...")
            # Parse narrative format
            import re
            
            # Split by sentence punctuation or commas
            sentences = re.split(r'[,.]', text)
            
            for sentence in sentences:
                sentence = sentence.strip()
                if not sentence:
                    continue
                
                sentence_lower = sentence.lower()
                logger.debug(f"          Processing sentence: '{sentence}'")
                
                # Find relation in sentence - check longer keys first to match "maternal grandfather" before "grandfather"
                found_relation = None
                sorted_relations = sorted(relation_mapping.items(), key=lambda x: len(x[0]), reverse=True)
                for rel_key, rel_name in sorted_relations:
                    if rel_key in sentence_lower:
                        found_relation = rel_name
                        break
                
                if not found_relation:
                    logger.warning(f"          ⚠️  No relation found in sentence")
                    continue
                
                # Extract condition using patterns
                condition_text = None
                
                # Pattern: "had [condition]"
                match = re.search(r'had (?:a )?(?:non fatal )?(.+?)(?:\s*$|,|\.)', sentence_lower)
                if match:
                    condition_text = match.group(1).strip()
                
                # Pattern: "died from [condition]"
                if not condition_text:
                    match = re.search(r'died from (.+?)(?:\s*$|,|\.)', sentence_lower)
                    if match:
                        condition_text = match.group(1).strip()
                
                # Pattern: "suffered from [condition]"
                if not condition_text:
                    match = re.search(r'suffered from (.+?)(?:\s*$|,|\.)', sentence_lower)
                    if match:
                        condition_text = match.group(1).strip()
                
                # Pattern: "has [condition]"
                if not condition_text:
                    match = re.search(r'has (?:a )?(.+?)(?:\s*$|,|\.)', sentence_lower)
                    if match:
                        condition_text = match.group(1).strip()
                
                if condition_text:
                    # Clean up condition text
                    condition_text = condition_text.replace('of the ', '').strip()
                    normalized = condition_corrections.get(condition_text, condition_text)
                    logger.debug(f"          Parsed: relation={found_relation}, condition='{normalized}'")
                    results.append({
                        'relation': found_relation,
                        'condition': normalized
                    })
                else:
                    logger.warning(f"          ⚠️  No condition pattern matched")
        
        # If narrative parsing didn't find anything or wasn't triggered, use structured parsing
        if not results:
            # Check if text contains multiple relation words scattered throughout
            # Pattern: "Grandad, cancer Nan, arthritis and hypertension dad, diabetes"
            # Need to detect relation words and split accordingly
            relation_words = sorted(relation_mapping.keys(), key=len, reverse=True)
            text_lower = text.lower()
            
            # Count how many relation words appear in the text
            relation_positions = []
            for rel_word in relation_words:
                # Find all occurrences of this relation word
                pos = 0
                while pos < len(text_lower):
                    pos = text_lower.find(rel_word, pos)
                    if pos == -1:
                        break
                    # Check if it's a word boundary (not part of another word)
                    if (pos == 0 or not text_lower[pos-1].isalnum()) and \
                       (pos + len(rel_word) >= len(text_lower) or not text_lower[pos + len(rel_word)].isalnum()):
                        relation_positions.append((pos, rel_word))
                    pos += 1
            
            # Sort by position
            relation_positions = sorted(relation_positions, key=lambda x: x[0])
            
            # If we found multiple relation words, split the text by those positions
            if len(relation_positions) >= 2:
                logger.debug(f"        [DEBUG] Found {len(relation_positions)} relation words at positions: {[(p, r) for p, r in relation_positions]}")
                entries = []
                for i, (pos, rel_word) in enumerate(relation_positions):
                    # Extract text from this relation to the next (or end)
                    start = pos
                    if i + 1 < len(relation_positions):
                        end = relation_positions[i + 1][0]
                    else:
                        end = len(text)
                    
                    entry_text = text[start:end].strip().rstrip(',').strip()
                    if entry_text:
                        entries.append(entry_text)
                        logger.debug(f"          Extracted entry: '{entry_text}'")
            
            # Otherwise use existing logic
            elif ';' in text:
                # Semicolon-delimited: "entry1; entry2; entry3"
                entries = [e.strip() for e in text.split(';') if e.strip()]
                logger.debug(f"        [DEBUG] Split by semicolon: {len(entries)} entries")
            else:
                # Check if this looks like "Condition - Relation, Condition - Relation" format
                # by counting how many " - " patterns we have
                dash_count = text.count(' - ')
                comma_count = text.count(',')
                
                # If we have multiple dashes and commas, likely format is "X - Y, Z - W"
                if dash_count > 1 and comma_count > 0:
                    # Split by commas - each part should be "Condition - Relation"
                    entries = [e.strip() for e in text.split(',') if e.strip()]
                    logger.debug(f"        [DEBUG] Split by comma (multiple dash pattern): {len(entries)} entries")
                elif dash_count == 1 and comma_count > 0:
                    # Single dash but multiple commas: "Relation, condition1, condition2"
                    # Keep as single entry
                    entries = [text.strip()]
                    logger.debug(f"        [DEBUG] Single entry with commas in condition list")
                else:
                    # Default: treat as single entry
                    entries = [text.strip()]
                    logger.debug(f"        [DEBUG] Single entry (default)")
            
            for entry in entries:
                logger.debug(f"          Processing entry: '{entry}'")
                
                # Split by dash or similar separators to separate condition from relation
                # Format: "Condition - Relation" (e.g., "Cancer - Father", "Diabetes - Mother")
                # Also support no-space format: "Brother-Cancer"
                parts = None
                for sep in [' - ', ' — ', ' – ', ': ', '-']:
                    if sep in entry:
                        parts = entry.split(sep, 1)
                        break
                
                # If no separator found, try comma-based format: "Relation, condition1, condition2"
                # OR check if entry starts with a relation word: "Grandad, cancer"
                if not parts or len(parts) != 2:
                    # Check if entry starts with a known relation word
                    entry_lower = entry.lower()
                    starts_with_relation = False
                    relation_found = None
                    
                    for rel_word in relation_words:
                        if entry_lower.startswith(rel_word):
                            # Check word boundary
                            if len(entry_lower) == len(rel_word) or not entry_lower[len(rel_word)].isalnum():
                                starts_with_relation = True
                                relation_found = rel_word
                                break
                    
                    if starts_with_relation and ',' in entry:
                        # Format: "Relation, condition(s)"
                        # Find where the relation word ends and extract everything after the comma
                        after_relation = entry[len(relation_found):].strip()
                        if after_relation.startswith(','):
                            after_relation = after_relation[1:].strip()
                        
                        relations_text = relation_found
                        condition_text = after_relation.lower()
                        logger.debug(f"          Parsed relation-first comma format: relation='{relations_text}', conditions='{condition_text}'")
                    elif ',' in entry:
                        # Try to parse "Relation, condition(s)" format (legacy)
                        comma_parts = [p.strip() for p in entry.split(',', 1)]
                        if len(comma_parts) >= 2:
                            # First part is relation, rest are conditions
                            relations_text = comma_parts[0].strip().lower()
                            condition_text = comma_parts[1].strip().lower()
                            logger.debug(f"          Parsed comma format: relation='{relations_text}', conditions='{condition_text}'")
                        else:
                            logger.warning(f"          ⚠️  Could not parse entry (no separator found)")
                            continue
                    else:
                        logger.warning(f"          ⚠️  Could not parse entry (no separator found)")
                        continue
                else:
                    # We have parts from dash split - determine which is condition vs relation
                    # Check if first part is a known relation word
                    first_part = parts[0].strip().lower()
                    second_part = parts[1].strip().lower()
                    
                    # Check if first part starts with or is a relation word
                    first_is_relation = any(
                        first_part.startswith(rel_word) and 
                        (len(first_part) == len(rel_word) or not first_part[len(rel_word)].isalnum())
                        for rel_word in relation_words
                    )
                    
                    if first_is_relation:
                        # Format is "Relation - Condition"
                        relations_text = first_part
                        condition_text = second_part
                        logger.debug(f"          Parsed dash format (relation-first): relation='{relations_text}', condition='{condition_text}'")
                    else:
                        # Format is "Condition - Relation"
                        condition_text = first_part
                        relations_text = second_part
                        logger.debug(f"          Parsed dash format (condition-first): condition='{condition_text}', relation='{relations_text}'")
                
                # Parse multiple relations
                relations = []
                for sep in [' & ', ' and ', ', ']:
                    if sep in relations_text:
                        relations = [r.strip() for r in relations_text.replace(' & ', ',').replace(' and ', ',').split(',')]
                        break
                
                if not relations:
                    relations = [relations_text]
                
                # Normalize relations
                normalized_relations = []
                for rel in relations:
                    rel = rel.strip()
                    normalized = relation_mapping.get(rel, rel.capitalize())
                    normalized_relations.append(normalized)
                
                # Handle multiple conditions in condition_text (e.g., "diabetes (Type II), prostate cancer")
                # Split by comma to get individual conditions
                conditions = [c.strip() for c in condition_text.split(',') if c.strip()]
                
                # Normalize each condition (check for spelling corrections)
                normalized_conditions = []
                for cond in conditions:
                    # Remove extra details in parentheses if full match exists
                    cond_cleaned = cond.strip()
                    normalized = condition_corrections.get(cond_cleaned, cond_cleaned)
                    normalized_conditions.append(normalized)
                
                logger.debug(f"          Parsed: relations={normalized_relations}, conditions={normalized_conditions}")
                
                # Create entry for each relation and each condition
                for relation in normalized_relations:
                    for condition in normalized_conditions:
                        results.append({
                            'relation': relation,
                            'condition': condition
                        })
        
        logger.debug(f"        [DEBUG] Parsed {len(results)} family history items from text")
        return results

    def _score_family_history(
        self,
        family_history: Any,
        multiplier: float,
        personal_conditions: list = None
    ) -> tuple:
        """
        Score family history using condition-specific genetic weights.
        
        Args:
            family_history: Survey response - can be:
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
        logger.debug(
            f"      _score_family_history: "
            f"input={family_history}, "
            f"type={type(family_history)}, "
            f"multiplier={multiplier}"
        )

        # Parse family history responses
        family_conditions = []
        
        # TEST DATA COMPATIBILITY: Check if it's a string (legacy text format)
        # Handles semicolon ("A; B"), dash-comma ("X - Y, Z - W"), narrative formats, and bracketed keys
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
                logger.debug(f"      [DEBUG] Parsed bracketed list, extracted {len(family_conditions)} conditions")
            else:
                # Check if it looks like structured/narrative text
                # Markers: semicolons, dashes, or narrative words (father, mother, had, died, etc.)
                has_separators = ';' in family_history or ' - ' in family_history
                has_narrative = any(word in family_history.lower() for word in 
                    ['father', 'mother', 'grandfather', 'grandmother', ' had ', ' died ', ' has '])
                
                if has_separators or has_narrative:
                    logger.debug(f"      [DEBUG] Detected text format (separators={has_separators}, narrative={has_narrative}), parsing...")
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
        # Multiple family members with same condition = strong genetic signal, not multiple comorbidities
        condition_tracking = {}  # {condition_key: {'relations': [list], 'metadata': {...}}}
        
        for idx, item in enumerate(family_conditions):
            relation = item['relation']
            condition = item['condition']
            
            # Convert to numeric key
            condition_key = self._parse_condition_to_key(condition)
            
            if condition_key is None:
                logger.debug(f"        family condition #{idx+1}: invalid value '{condition}' (relation: {relation})")
                continue
            
            # Skip "None" sentinel
            if condition_key == 1:
                logger.debug(f"        family condition #{idx+1}: key={condition_key} (None) skipped")
                continue
            
            # Skip if this condition already exists in personal conditions
            # Personal conditions override family history (no point in family risk if you already have it)
            if personal_conditions and condition_key in personal_conditions:
                condition_name = self.condition_metadata.get(condition_key, {}).get('name', f'Unknown ({condition_key})')
                logger.debug(
                    f"        family condition #{idx+1}: "
                    f"key={condition_key}, "
                    f"name={condition_name} "
                    f"(skipped - already in personal conditions)"
                )
                continue
            
            # Get condition metadata for genetic component and family weight
            metadata = self.condition_metadata.get(condition_key, {})
            has_genetic = metadata.get('has_genetic', False)
            condition_name = metadata.get('name', f'Unknown ({condition_key})')
            
            if not has_genetic:
                logger.debug(
                    f"        family condition #{idx+1}: "
                    f"relation={relation}, "
                    f"key={condition_key}, "
                    f"name={condition_name}, "
                    f"no genetic component (skipped)"
                )
                continue
            
            # Track this condition
            if condition_key not in condition_tracking:
                condition_tracking[condition_key] = {
                    'relations': [],
                    'metadata': metadata
                }
            
            condition_tracking[condition_key]['relations'].append(relation)
            logger.debug(f"        family condition #{idx+1}: relation={relation}, key={condition_key}, name={condition_name}")
        
        # Now score each unique condition once
        # Multiple family members with same condition strengthens genetic signal but doesn't duplicate comorbidity
        total_score = 0.0
        
        for condition_key, tracking_data in condition_tracking.items():
            relations = tracking_data['relations']
            metadata = tracking_data['metadata']
            
            family_weight = metadata.get('family_weight', 0.1)
            condition_name = metadata.get('name', f'Unknown ({condition_key})')
            
            # Get Charlson weight (if any)
            charlson_weight = self.comorbidity_weights.get(condition_key, 0.0)
            
            # Score = Charlson weight (or 1.0) × family_weight × multiplier
            # Scored ONCE per unique condition, regardless of number of family members
            base_weight = charlson_weight if charlson_weight > 0 else 1.0
            contribution = base_weight * family_weight * multiplier
            
            # Note: Multiple family members indicate stronger genetic signal
            # This could optionally be factored in, but for comorbidity scoring we count each condition once
            relation_summary = ', '.join(relations) if len(relations) <= 3 else f"{len(relations)} family members"
            
            logger.debug(
                f"        scoring unique condition: "
                f"key={condition_key}, "
                f"name={condition_name}, "
                f"affected={relation_summary}, "
                f"charlson={charlson_weight}, "
                f"family_weight={family_weight}, "
                f"contribution={contribution}"
            )
            
            total_score += contribution

        # Extract unique condition keys for risk factor scoring
        unique_condition_keys = list(condition_tracking.keys())
        
        logger.debug(f"      _score_family_history: {len(condition_tracking)} unique conditions scored, total={total_score}")
        return total_score, unique_condition_keys
