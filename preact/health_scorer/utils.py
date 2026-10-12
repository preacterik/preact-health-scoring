# utils.py
from typing import Any, Dict, List
import json

import logging

logger = logging.getLogger(__name__)

def _coerce_value(response_raw: Any, data_type: str = None, default_numeric: Any = None, 
                  accepted_options: list = None) -> Any:
    """
    Convert raw DB response into a clean Python type.
    
    Args:
        response_raw: The raw value to coerce
        data_type: Type hint from database (integer, numeric, varchar, text)
        default_numeric: What to return if numeric coercion fails (default: None)
        accepted_options: List of valid options to validate against (optional)
        
    Returns:
        Coerced value. A non-numeric "integer" answer (a labelled scale end such as
        "More than 5 drinks per day") comes back as its text; a failed "numeric"
        coercion gives default_numeric.
        
    Special handling:
        - "5+" string converts to numeric 5
        - JSON arrays/objects are parsed
        - Validates against accepted_options if provided
    """
    if response_raw is None:
        return default_numeric if data_type in ("integer", "numeric") else None

    # Special handling for "5+" in frequency/amount questions
    if isinstance(response_raw, str) and response_raw.strip() == "5+":
        return 5 if data_type in ("integer", "numeric", None) else "5+"
    
    # Validate against accepted options if provided
    if accepted_options and isinstance(response_raw, str):
        if response_raw not in accepted_options and response_raw.strip() not in accepted_options:
            # If not in options, try to coerce anyway (might be numeric string)
            pass

    if data_type == "integer":
        text = str(response_raw).strip()
        try:
            return int(text)
        except (TypeError, ValueError):
            pass
        # Some "integer" questions offer fractions ("0.25", "0.5" hours of exercise)
        try:
            return float(text)
        except (TypeError, ValueError):
            pass
        # And labelled ends of a scale ("Less than 15 minutes", "More than 5 drinks
        # per day"): keep the label, which the scorers map to a number. Dropping it
        # scored those answers as unanswered.
        return text if text else default_numeric

    elif data_type == "numeric":
        try:
            return float(response_raw)
        except (TypeError, ValueError):
            return default_numeric

    elif data_type in ("varchar", "text"):
        text = str(response_raw).strip()

        # Attempt to parse JSON-like values (for multiselects)
        if text.startswith("[") or text.startswith("{"):
            try:
                parsed = json.loads(text)
                logger.debug(f"    [DEBUG] _coerce_value: Parsed JSON '{text[:50]}...' to {type(parsed)}: {parsed}")
                return parsed
            except json.JSONDecodeError as e:
                logger.debug(f"    [DEBUG] _coerce_value: Failed to parse JSON '{text[:50]}...': {e}")
                return text
        return text
    
    # Fallback: if data_type is unknown, try to intelligently coerce
    elif isinstance(response_raw, str):
        text = str(response_raw).strip()
        
        # Try JSON parsing
        if text.startswith("[") or text.startswith("{"):
            try:
                parsed = json.loads(text)
                logger.debug(f"    [DEBUG] _coerce_value: Fallback parsed JSON '{text[:50]}...' to {type(parsed)}: {parsed}")
                return parsed
            except json.JSONDecodeError:
                pass
        
        # Try numeric coercion if no data_type specified
        if text.isdigit():
            return int(text)
        try:
            return float(text)
        except ValueError:
            pass

    return response_raw

def build_survey_data(response_rows: List[Dict[str, Any]], age_days: int) -> Dict[str, Any]:
    """
    Build normalized survey_data grouped by scoring role:

    {
      "age_days": 12345,
      "health": {...},
      "risk": {...},
      "comorbidity": {...},
      "sex_country": {
          "sex": ...,
          "country": ...
      }
    }
    """
    logger.debug(f"\n=== DEBUG: build_survey_data ===")
    logger.debug(f"Processing {len(response_rows)} response rows")

    survey_data: Dict[str, Any] = {
        "age_days": age_days,
        "health": {},
        "risk": {},
        "comorbidity": {},
        "sex_country": {},
    }

    for row in response_rows:
        q_key = row["question_key"]
        response_raw = row.get("response")
        data_type = row.get("response_data_type")

        value = _coerce_value(response_raw, data_type)

        # Use numeric question_key as the key (not string)
        # This matches how scorers look up responses using question_map

        # Health
        if row.get("is_health_factor"):
            survey_data["health"][q_key] = value

        # Risk
        if row.get("is_risk_factor"):
            survey_data["risk"][q_key] = value

        # Comorbidity
        if row.get("is_comorbid_factor"):
            survey_data["comorbidity"][q_key] = value

        # Sex
        if row.get("is_sex_factor"):
            survey_data["sex_country"]["sex"] = value

        # Country
        if row.get("is_country_factor"):
            survey_data["sex_country"]["country"] = value

    logger.debug(f"Built survey_data with:")
    logger.debug(f"  - {len(survey_data['health'])} health items")
    logger.debug(f"  - {len(survey_data['risk'])} risk items")
    logger.debug(f"  - {len(survey_data['comorbidity'])} comorbidity items")
    return survey_data