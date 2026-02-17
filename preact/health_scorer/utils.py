# preact/health_scorer/utils.py
"""
Utility functions for health scoring module.
"""
from typing import Any, Dict, List
import json


def _coerce_value(raw_value: Any, expected_type: str) -> Any:
    """
    Coerce survey response to expected type.
    
    Args:
        raw_value: Raw response value from database
        expected_type: Expected type ('int', 'float', 'str', 'bool', 'json')
    
    Returns:
        Coerced value of expected type
    """
    if raw_value is None:
        return None
    
    if expected_type == 'int':
        try:
            return int(raw_value)
        except (ValueError, TypeError):
            return None
    
    elif expected_type == 'float':
        try:
            return float(raw_value)
        except (ValueError, TypeError):
            return None
    
    elif expected_type == 'str':
        return str(raw_value)
    
    elif expected_type == 'bool':
        if isinstance(raw_value, bool):
            return raw_value
        if isinstance(raw_value, str):
            return raw_value.lower() in ('true', 'yes', '1', 't', 'y')
        return bool(raw_value)
    
    elif expected_type == 'json':
        if isinstance(raw_value, (dict, list)):
            return raw_value
        if isinstance(raw_value, str):
            try:
                return json.loads(raw_value)
            except json.JSONDecodeError:
                return None
        return None
    
    return raw_value


def build_survey_data(
    responses: List[Dict[str, Any]],
    question_mapping: Dict[str, int]
) -> Dict[str, Any]:
    """
    Build a dictionary of survey responses indexed by question_id.
    
    Args:
        responses: List of response dictionaries from database
        question_mapping: Dict mapping question_id to question_key
    
    Returns:
        Dict indexed by question_id with response values
    """
    survey_data = {}
    
    for resp in responses:
        question_id = resp.get('question_id')
        if not question_id:
            continue
        
        # Get response value
        value = resp.get('response')
        
        # Coerce based on response_data_type
        data_type = resp.get('response_data_type', 'string')
        if data_type == 'integer':
            value = _coerce_value(value, 'int')
        elif data_type == 'numeric':
            value = _coerce_value(value, 'float')
        elif data_type == 'boolean':
            value = _coerce_value(value, 'bool')
        elif data_type == 'jsonb':
            value = _coerce_value(value, 'json')
        else:
            value = _coerce_value(value, 'str')
        
        survey_data[question_id] = value
    
    return survey_data
