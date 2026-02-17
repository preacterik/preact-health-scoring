# preact/health_scorer/comorbidity_factor_redesigned.py
"""
Comorbidity Factor Scorer (Redesigned)

This is the v0.2.0 equivalent of ComorbidityFactorScorer.
Instead of returning unbounded Charlson sums, we normalize:

    C ∈ [0, 1]

Where:
  - C = 0 means no comorbid burden
  - C = 1 means maximum chronic disease burden

Normalization approach:
  - raw_charlson = sum of personal Charlson weights + family history adjustments
  - C = min(1.0, raw_charlson / C_MAX)
  - C_MAX chosen to represent "severe multi-morbidity" threshold
"""
from typing import Dict, Any, List, Tuple
from .db import fetch_health_conditions, fetch_family_history


class ComorbidityFactorScorer:
    """
    Redesigned Comorbidity Factor Scorer for v0.2.0
    
    Returns normalized index C ∈ [0, 1]:
      - C=0: no comorbid conditions
      - C=1: maximum chronic disease burden (raw_charlson >= C_MAX)
    
    Formula:
      C = min(1.0, raw_charlson / C_MAX)
    
    Where raw_charlson = personal_charlson + family_charlson:
      - personal_charlson = Σ(charlson_weight) for active conditions
      - family_charlson = Σ(charlson_weight × family_weight) for genetic conditions
    """
    
    C_MAX = 10.0  # Normalization threshold (based on clinical interpretation)
    
    def __init__(self):
        """Initialize comorbidity scorer with health condition lookup tables."""
        print("\n=== ComorbidityFactorScorer (Redesigned v0.2.0) ===")
        
        # Load health condition data
        self.weights, self.name_to_key, self.metadata = fetch_health_conditions()
        print(f"Loaded {len(self.weights)} health conditions from dim_health_conditions")
        print(f"  Charlson-weighted conditions: {sum(1 for w in self.weights.values() if w > 0)}")
        print(f"  Conditions with genetic component: {sum(1 for m in self.metadata.values() if m.get('has_genetic'))}")
    
    def compute(
        self,
        survey_responses: List[Dict[str, Any]],
        survey_key: int,
        user_key: int = None,
        anonymous_id: str = None
    ) -> Tuple[float, Dict[str, Any]]:
        """
        Compute normalized comorbidity factor C ∈ [0, 1]
        
        Args:
            survey_responses: List of survey response dictionaries
            survey_key: Survey identifier
            user_key: User identifier (for family history lookup)
            anonymous_id: Anonymous session ID (alternative to user_key)
        
        Returns:
            (C, diagnostics) where:
              - C: Normalized comorbidity index [0, 1]
              - diagnostics: Dict with breakdown of calculations
        """
        print(f"\n--- Computing Redesigned Comorbidity Factor ---")
        
        # Extract all condition responses
        condition_responses = [
            r for r in survey_responses
            if r.get('is_comorbid_factor') is True
        ]
        print(f"Found {len(condition_responses)} comorbid factor responses")
        
        # Parse personal conditions
        personal_conditions = self._parse_personal_conditions(condition_responses)
        print(f"Personal conditions: {personal_conditions}")
        
        # Calculate personal Charlson sum
        personal_charlson = self._calculate_personal_charlson(personal_conditions)
        print(f"Personal Charlson raw score: {personal_charlson:.3f}")
        
        # Get family history (only for genetic conditions)
        family_history = fetch_family_history(
            survey_key=survey_key,
            user_key=user_key,
            anonymous_id=anonymous_id
        )
        print(f"Fetched family history for {len(family_history)} condition(s)")
        
        # Calculate family history Charlson contribution
        family_charlson, family_conditions = self._calculate_family_charlson(family_history)
        print(f"Family history Charlson contribution: {family_charlson:.3f}")
        print(f"Family conditions: {family_conditions}")
        
        # Total raw Charlson
        raw_charlson = personal_charlson + family_charlson
        print(f"Raw Charlson total: {raw_charlson:.3f}")
        
        # Normalize to [0, 1]
        C = min(1.0, raw_charlson / self.C_MAX)
        print(f"Normalized C (capped at 1.0): {C:.4f}")
        
        # Diagnostics
        diagnostics = {
            'personal_conditions': personal_conditions,
            'personal_count': len(personal_conditions),
            'personal_charlson_raw': personal_charlson,
            'family_conditions': family_conditions,
            'family_count': len(family_conditions),
            'family_charlson_raw': family_charlson,
            'raw_charlson': raw_charlson,
            'C': C,
            'C_MAX': self.C_MAX,
            'is_capped': raw_charlson > self.C_MAX,
            'notes': f"C = min(1.0, {raw_charlson:.3f} / {self.C_MAX}) = {C:.4f}"
        }
        
        print(f"→ Comorbidity Factor C = {C:.4f} [personal={personal_charlson:.2f}, family={family_charlson:.2f}, capped={'YES' if diagnostics['is_capped'] else 'NO'}]")
        
        return C, diagnostics
    
    def _parse_personal_conditions(self, condition_responses: List[Dict[str, Any]]) -> List[int]:
        """
        Extract condition_key values from survey responses.
        
        Returns:
            List of condition_key integers for active conditions
        """
        personal_conditions = []
        
        for resp in condition_responses:
            # response_data_type tells us what format the response is in
            data_type = resp.get('response_data_type', 'string')
            response = resp.get('response')
            
            if data_type == 'jsonb' and isinstance(response, dict):
                # Extract condition_keys from JSONB response
                # Format: {"conditions": [{"condition_key": 5, "name": "Asthma"}, ...]}
                conditions = response.get('conditions', [])
                for cond in conditions:
                    if isinstance(cond, dict) and 'condition_key' in cond:
                        personal_conditions.append(cond['condition_key'])
            elif data_type == 'integer':
                # Direct condition_key value
                if response and response != 0:  # 0 typically means "None"
                    personal_conditions.append(response)
            else:
                # String format: comma-separated names or keys
                if response and response.lower() != 'none':
                    # Try to map condition names to keys
                    parts = [p.strip() for p in response.split(',')]
                    for part in parts:
                        # Try numeric key first
                        if part.isdigit():
                            personal_conditions.append(int(part))
                        # Try name lookup
                        elif part in self.name_to_key:
                            personal_conditions.append(self.name_to_key[part])
        
        # Deduplicate
        return list(set(personal_conditions))
    
    def _calculate_personal_charlson(self, condition_keys: List[int]) -> float:
        """
        Calculate raw Charlson score for personal conditions.
        
        Args:
            condition_keys: List of condition_key values
        
        Returns:
            Sum of Charlson weights for these conditions
        """
        total = 0.0
        for key in condition_keys:
            weight = self.weights.get(key, 0.0)
            if weight > 0:
                name = self.metadata.get(key, {}).get('name', f'Unknown (key={key})')
                print(f"  + {name}: charlson_weight={weight}")
                total += weight
        
        return total
    
    def _calculate_family_charlson(
        self,
        family_history: Dict[int, List[Dict[str, Any]]]
    ) -> Tuple[float, List[Dict[str, Any]]]:
        """
        Calculate family history contribution to Charlson score.
        
        Only genetic conditions contribute to family history burden.
        Weight is scaled by family_risk_weight from metadata.
        
        Args:
            family_history: Dict mapping condition_key to list of family member records
        
        Returns:
            (family_charlson, family_conditions) where:
              - family_charlson: Weighted sum from family history
              - family_conditions: List of dicts with condition details
        """
        family_charlson = 0.0
        family_conditions = []
        
        for condition_key, members in family_history.items():
            # Check if condition has genetic component
            metadata = self.metadata.get(condition_key, {})
            if not metadata.get('has_genetic', False):
                print(f"  Skipping non-genetic family condition: {metadata.get('name', f'key={condition_key}')}")
                continue
            
            # Get Charlson weight and family scaling factor
            charlson_weight = self.weights.get(condition_key, 0.0)
            if charlson_weight == 0:
                continue  # Not a Charlson-scored condition
            
            family_weight = metadata.get('family_weight', 0.1)  # Default 10% contribution
            
            # Each family member contributes according to their relationship
            # (for now, we use a simple approach: count unique family members)
            member_count = len(members)
            contribution = charlson_weight * family_weight * member_count
            
            family_charlson += contribution
            family_conditions.append({
                'condition_key': condition_key,
                'condition_name': metadata.get('name'),
                'charlson_weight': charlson_weight,
                'family_weight': family_weight,
                'member_count': member_count,
                'contribution': contribution
            })
            
            print(f"  + Family history: {metadata.get('name')} × {member_count} member(s) → {contribution:.3f}")
        
        return family_charlson, family_conditions
