# preact/health_scorer/db.py
import os
import psycopg2
import psycopg2.extras
from psycopg2.extras import RealDictCursor
from typing import List, Dict, Any, Tuple, Optional

import logging

logger = logging.getLogger(__name__)

# Connection
class _ClosingConnection(psycopg2.extensions.connection):
    """
    A psycopg2 connection whose `with` block also closes it.

    Plain psycopg2 only commits/rolls back on leaving `with conn:` and keeps the
    connection open until it is garbage-collected. One score opens a dozen
    connections, so close them deterministically on the shared droplet.
    """

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


def get_connection():
    """New connection from DB_* env vars; use as `with get_connection() as conn:`."""
    return psycopg2.connect(
        host=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        connection_factory=_ClosingConnection,
    )

# Validation
def survey_exists(
    survey_key: int,
    user_key: Optional[int] = None,
    anonymous_id: Optional[str] = None
) -> bool:
    """
    Check if a survey exists for a given survey_key and user_key or anonymous_id.
    """
    sql = """
    SELECT 1
    FROM survey.fact_survey
    WHERE survey_key = %s
      AND (
            (%s IS NOT NULL AND user_key = %s)
         OR (%s IS NOT NULL AND anonymous_id = %s)
      );
    """
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(sql, (survey_key, user_key, user_key, anonymous_id, anonymous_id))
        return cur.fetchone() is not None

# Fetch survey response
def fetch_survey_responses(
    survey_key: int,
    user_key: Optional[int] = None,
    anonymous_id: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Fetch the latest survey responses for a given survey_key.
    
    Returns:
        List of dictionaries, one per question.
    Raises:
        ValueError if no responses are found.
    """
    sql = """
    SELECT
        fsr.question_key,
        fsr.response,
        fsr.response_data_type,
        q.question_id,
        q.question_type,
        q.is_health_factor,
        q.is_risk_factor,
        q.is_comorbid_factor,
        q.is_sex_factor,
        q.is_country_factor,
        to_char(d.date_actual, 'YYYY-MM-DD') AS response_date
    FROM survey.fact_survey_responses fsr
    JOIN survey.dim_survey_questions q
        ON q.question_key = fsr.question_key
    LEFT JOIN survey.v_dim_date d
        ON d.date_key = fsr.response_date_key
    WHERE fsr.survey_key = %s
      AND fsr.superseded_response_key IS NULL
      AND (%s IS NOT NULL AND fsr.user_key = %s OR %s IS NOT NULL AND fsr.anonymous_id = %s)
    ORDER BY fsr.question_key;
    """
    # error if there is no latest response found for the survey/user combination of anonymous user
    with get_connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(sql, (survey_key, user_key, user_key, anonymous_id, anonymous_id))
        rows = cur.fetchall()
        if not rows:
            raise ValueError("No latest responses found for survey_key/user_key or anonymous_id")
        return rows

# Grabs age in days
def fetch_age_days(survey_key: int, user_key: int) -> int:
    sql = """
    SELECT age_days
    FROM survey.fact_survey
    WHERE survey_key = %s
      AND user_key = %s;
    """
    # error if no such survey/user or age in days is NULL
    with get_connection() as conn, conn.cursor() as cur:
        cur.execute(sql, (survey_key, user_key))
        row = cur.fetchone()
        if not row:
            raise ValueError("No fact_survey row for survey_key/user_key")
        if row[0] is None:
            raise ValueError("age_days is NULL for survey_key/user_key")
        return int(row[0])

# grab risk indicator lookup table
def fetch_risk_lookup():
    """
    Load full WHO risk lookup table for scoring.
    Returns dict indexed by risk_id for O(1) lookup performance.
    """
    logger.debug(f"\n=== DEBUG: fetch_risk_lookup ===")
    sql = """
    SELECT
        risk_id,
        age_lower_days,
        age_upper_days,
        risk_abbrev,
        risk_factor,
        age_factor,
        risk_name
    FROM survey.v_lookup_risk_factor;
    """

    with get_connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(sql)
        rows = cur.fetchall()
        # Index by risk_id for fast primary key lookup
        risk_lookup = {row['risk_id']: row for row in rows}
        
        logger.debug(f"Loaded {len(risk_lookup)} risk factor entries indexed by risk_id")
        logger.debug(f"Sample risk_ids: {list(risk_lookup.keys())[:10]}")
        
        # Show some examples of risk factor mappings
        hbp_entries = [k for k in risk_lookup.keys() if k.startswith('HBP')]
        if hbp_entries:
            logger.debug(f"Example HBP (Hypertension) risk_ids: {hbp_entries}")
        
        return risk_lookup

def fetch_social_determinant_weights() -> Dict[str, float]:
    """
    Fetch the weighted contribution for each factor based on social determinants.
    
    Returns:
        Dict mapping factor_name to total_weight: 
        {"health_factor": 0.234, "risk_factor": 0.189, "comorbidity_factor": 0.156}
    
    Calculation: For each factor, SUM(mix_weight × global_weight) across all determinants
    """
    sql = """
    SELECT 
        mix.factor_name,
        SUM(mix.mix_weight * dim.weight) as total_weight
    FROM survey.v_lookup_factor_determinant_mix mix
    JOIN survey.v_dim_social_determinants dim 
        ON mix.determinant_name = dim.determinant_name
    WHERE mix.updated_at = (
        SELECT MAX(updated_at) 
        FROM survey.v_lookup_factor_determinant_mix m2 
        WHERE m2.factor_name = mix.factor_name
    )
    GROUP BY mix.factor_name;
    """
    
    logger.debug(f"\n=== DEBUG: fetch_social_determinant_weights ===")
    try:
        with get_connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql)
            rows = cur.fetchall()
            logger.debug(f"Query returned {len(rows)} rows")
            
            if rows:
                logger.debug(f"Raw query results:")
                for row in rows:
                    factor_name = row["factor_name"]
                    total_weight = float(row["total_weight"])
                    logger.debug(f"  - {factor_name}: {total_weight:.6f}")
                    # Highlight if weight is exactly 1.0 (might indicate issue)
                    if total_weight == 1.0:
                        logger.warning(f"    ⚠️  WARNING: Weight is exactly 1.0 - verify this is intentional")
            else:
                logger.warning(f"⚠️  WARNING: Query returned 0 rows - tables may not exist or be empty")
                logger.debug(f"   Tables needed: common.lookup_factor_determinant_mix, common.dim_social_determinants")
            
            result = {row["factor_name"]: float(row["total_weight"]) for row in rows}
            logger.debug(f"Returning: {result}")
            return result
            
    except Exception as e:
        logger.error(f"⚠️  ERROR querying social determinant weights: {e}")
        logger.debug(f"   This is expected if tables don't exist yet. Returning empty dict (weights will default to 1.0)")
        return {}

# Get question mapping
def fetch_question_mapping() -> Dict[str, int]:
    """
    Returns: {"education": 12, "employment": 11, ...}
    Maps question_id to question_key (numeric)
    """
    with get_connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT question_key, question_id
            FROM survey.dim_survey_questions
            WHERE is_active = true
        """)
        rows = cur.fetchall()
    
    # Build mapping: {"education": 12, "employment": 11, ...}
    return {row["question_id"]: row["question_key"] for row in rows}

def fetch_mental_health_factor_lookup() -> Dict[int, list]:
    """
    Fetch mental health factor lookup data from common.lookup_mental_health_factor
    
    Note: mentalhealthcondition_key IS condition_key from dim_health_conditions.
    The lookup table uses mentalhealthcondition_key as column name for backward compatibility,
    but it has a foreign key constraint directly to dim_health_conditions(condition_key).
    
    Returns: {
        3: [  # condition_key 3 (aliased as mentalhealthcondition_key in lookup table)
            {"condition_name": "Anxiety/Panic Attacks", "condition_category": "Anxiety disorders", "gender": "Male", "prevalence": 0.00475, "severity": 4.1},
            {"condition_name": "Anxiety/Panic Attacks", "condition_category": "Anxiety disorders", "gender": "Female", "prevalence": 0.05985, "severity": 4.1},
        ],
        ...
    }
    """
    with get_connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT 
                lm.mentalhealthcondition_key,
                dh.condition_name,
                dh.condition_category,
                lm.gender,
                lm.prevalence,
                lm.severity
            FROM survey.v_lookup_mental_health_factor lm
            JOIN survey.v_dim_health_conditions dh 
                ON lm.mentalhealthcondition_key = dh.condition_key
            WHERE lm.is_active = true
              AND (dh.condition_category LIKE 'mental_health%' 
                   OR dh.condition_category IN ('Anxiety disorders', 'Depression', 'Bipolar disorder', 'Eating disorders', 'Schizophrenia'))
            ORDER BY lm.mentalhealthcondition_key, lm.gender
        """)
        rows = cur.fetchall()
    
    # Group by mentalhealthcondition_key
    mapping = {}
    for row in rows:
        key = row["mentalhealthcondition_key"]
        if key not in mapping:
            mapping[key] = []
        mapping[key].append({
            "condition_name": row["condition_name"],
            "condition_category": row["condition_category"],
            "gender": row["gender"],
            "prevalence": float(row["prevalence"]),
            "severity": float(row["severity"])
        })
    
    return mapping

def fetch_question_response_options() -> Dict[str, Dict[str, Any]]:
    """
    Load question metadata and the `responses` jsonb from survey.dim_survey_questions.

    Returns a mapping:
      {
        "education": {
           "question_key": 12,
           "accepted_responses": <python obj from jsonb>  # list/dict/None
        },
        ...
      }
    """
    with get_connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT question_key, question_id, response
            FROM survey.dim_survey_questions
            WHERE is_active = true
        """)
        rows = cur.fetchall()

    mapping: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        qid = r.get("question_id")
        if not qid:
            continue
        qk = r.get("question_key")
        mapping[qid] = {
            "question_key": qk,
            "accepted_responses": r.get("response")  # psycopg2 will return Python object for jsonb
        }
    return mapping

def fetch_health_conditions() -> tuple[Dict[int, float], Dict[str, int], Dict[int, Dict[str, Any]]]:
    """
    Fetch health conditions data from common.dim_health_conditions.
    
    Returns:
        Tuple of:
        - weights: Dict mapping condition_key to charlson_weight:
          {2: 1.0, 3: 1.0, ..., 21: 6.0, 22: 6.0, 23: 6.0, 30: 0.0, ...}
        - name_to_key: Dict mapping condition_name to condition_key:
          {"Asthma": 25, "Diabetes Mellitus Type I": 11, ...}
        - condition_metadata: Dict mapping condition_key to metadata:
          {2: {'environmental_risks': [...], 'has_genetic': True, 'family_weight': 0.1}, ...}
    """
    logger.debug(f"\n=== DEBUG: fetch_health_conditions ===")
    try:
        with get_connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT 
                    condition_key,
                    condition_name,
                    condition_category,
                    charlson_weight,
                    environmental_risk_tags,
                    behavioral_risk_tags,
                    has_genetic_component,
                    family_risk_weight,
                    risk_factor_mappings
                FROM survey.v_dim_health_conditions
                WHERE is_active = TRUE
                  AND condition_name != 'None'
                ORDER BY condition_key
            """)
            rows = cur.fetchall()
            logger.debug(f"Fetched {len(rows)} health condition records from database")
            
            weights = {}
            name_to_key = {}
            condition_metadata = {}
            
            for row in rows:
                key = row["condition_key"]
                name = row["condition_name"]
                
                weights[key] = float(row["charlson_weight"])
                name_to_key[name] = key
                condition_metadata[key] = {
                    'name': name,
                    'category': row["condition_category"],
                    'environmental_risks': row["environmental_risk_tags"] or [],
                    'behavioral_risks': row["behavioral_risk_tags"] or [],
                    'has_genetic': row["has_genetic_component"],
                    'family_weight': float(row["family_risk_weight"]) if row["family_risk_weight"] else 0.1,
                    'risk_factor_mappings': row.get("risk_factor_mappings") or []
                }
            
            # Show summary
            charlson_conditions = {k: v for k, v in weights.items() if v > 0}
            genetic_conditions = {k: v for k, v in condition_metadata.items() if v['has_genetic']}
            risk_mapped_conditions = {k: v for k, v in condition_metadata.items() if v.get('risk_factor_mappings')}
            logger.debug(f"  Total conditions: {len(weights)}")
            logger.debug(f"  Conditions with Charlson weights: {len(charlson_conditions)}")
            logger.debug(f"  Conditions with genetic component: {len(genetic_conditions)}")
            logger.debug(f"  Conditions with WHO risk factor mappings: {len(risk_mapped_conditions)}")
            logger.debug(f"  Name-to-key mappings: {len(name_to_key)}")
            
            # Show which conditions map to risk factors
            if risk_mapped_conditions:
                logger.debug(f"\n  Conditions with risk factor mappings:")
                for key, meta in risk_mapped_conditions.items():
                    risk_ids = meta.get('risk_factor_mappings', [])
                    logger.debug(f"    - {meta['name']} (key={key}): {risk_ids}")
            
            return weights, name_to_key, condition_metadata
    except Exception as e:
        logger.error(f"⚠️  ERROR fetching health conditions: {e}")
        logger.debug(f"   Returning empty dicts")
        return {}, {}, {}

def fetch_family_history(
    survey_key: int,
    user_key: Optional[int] = None,
    anonymous_id: Optional[str] = None
) -> Dict[int, List[Dict[str, Any]]]:
    """
    Fetch family health history for a user.
    
    Returns:
        Dict mapping condition_key to list of family members with that condition:
        {5: [{'member': 'Father', 'status': 'deceased', 'age_at_diagnosis': 65}, ...], ...}
    """
    logger.debug(f"\n=== DEBUG: fetch_family_history ===")
    try:
        with get_connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT 
                    fh.condition_key,
                    df.familyhx_name as family_member,
                    fh.relationship_status,
                    fh.age_at_diagnosis,
                    fh.severity
                FROM survey.v_fact_family_health_history fh
                JOIN survey.v_dim_familyhx df ON fh.family_member_key = df.familyhx_key
                WHERE (%s IS NOT NULL AND fh.user_key = %s)
                   OR (%s IS NOT NULL AND fh.user_key = (
                       SELECT user_key FROM survey.fact_survey 
                       WHERE anonymous_id = %s AND survey_key = %s LIMIT 1
                   ))
                ORDER BY fh.condition_key, df.familyhx_name
            """, (user_key, user_key, anonymous_id, anonymous_id, survey_key))
            rows = cur.fetchall()
            logger.debug(f"Fetched {len(rows)} family history records")
            
            # Group by condition_key
            family_history = {}
            for row in rows:
                condition_key = row["condition_key"]
                if condition_key not in family_history:
                    family_history[condition_key] = []
                
                family_history[condition_key].append({
                    'member': row["family_member"],
                    'status': row["relationship_status"],
                    'age_at_diagnosis': row["age_at_diagnosis"],
                    'severity': row["severity"]
                })
            
            return family_history
    except Exception as e:
        logger.error(f"⚠️  ERROR fetching family history: {e}")
        logger.debug(f"   Returning empty dict")
        return {}

def fetch_lookup_tables(family_history: Optional[Dict[int, List[Dict[str, Any]]]] = None) -> Dict[str, Any]:
    """
    Load the reference tables the v0.2.0 scorer needs, in the shape
    compute_health_score_from_data() expects as `lookup_tables`.

    family_history is per-user, so callers pass it in (from fetch_family_history
    or the request body); everything else is shared reference data.
    """
    question_map = fetch_question_mapping()
    question_options = fetch_question_response_options()
    mental_health_lookup = fetch_mental_health_factor_lookup()
    risk_lookup = fetch_risk_lookup()
    determinant_weights = fetch_social_determinant_weights()
    condition_weights, condition_name_to_key, condition_metadata = fetch_health_conditions()
    return {
        'question_map': question_map,
        'question_options': question_options,
        'mental_health_lookup': mental_health_lookup,
        'risk_lookup': risk_lookup,
        'determinant_weights': determinant_weights,
        'condition_weights': condition_weights,
        'condition_name_to_key': condition_name_to_key,
        'condition_metadata': condition_metadata,
        'family_history': family_history if family_history is not None else {},
    }

# Save factors and health score
def save_survey_scores(
    survey_key: int,
    health_factor: float,
    risk_factor: float,
    comorbid_factor: float,
    health_score: float,
    user_key: Optional[int] = None,
    anonymous_id: Optional[str] = None
) -> None:
    """
    Save survey scores to fact_survey and snapshot previous scores in fact_survey_history.
    Works for logged-in users or anonymous sessions.
    """
    with get_connection() as conn, conn.cursor() as cur:
        # Insert current row into fact_survey_history if it exists
        cur.execute(
            """
            INSERT INTO survey.fact_survey_history (
                survey_key,
                user_key,
                anonymous_id,
                survey_date_key,
                age_days,
                response_datetime,
                health_factor,
                risk_factor,
                comorbid_factor,
                health_score
            )
            SELECT
                survey_key,
                user_key,
                anonymous_id,
                survey_date_key,
                age_days,
                response_datetime,
                health_factor,
                risk_factor,
                comorbid_factor,
                health_score
            FROM survey.fact_survey
            WHERE survey_key = %s
              AND (
                    (%s IS NOT NULL AND user_key = %s)
                 OR (%s IS NOT NULL AND anonymous_id = %s)
              );
            """,
            (survey_key, user_key, user_key, anonymous_id, anonymous_id)
        )

        # Get previous survey for metrics calculation
        cur.execute(
            """
            SELECT 
                survey_key,
                health_score,
                health_factor,
                risk_factor,
                comorbid_factor,
                response_datetime
            FROM survey.fact_survey
            WHERE survey_key != %s
              AND (
                    (%s IS NOT NULL AND user_key = %s)
                 OR (%s IS NOT NULL AND anonymous_id = %s)
              )
              AND health_score IS NOT NULL
            ORDER BY response_datetime DESC
            LIMIT 1;
            """,
            (survey_key, user_key, user_key, anonymous_id, anonymous_id)
        )
        prev_survey = cur.fetchone()

        # Calculate metrics if previous survey exists
        prev_survey_key = None
        prev_health_score = None
        prev_health_factor = None
        prev_risk_factor = None
        prev_comorbid_factor = None
        prev_response_datetime = None
        change_health_score = None
        change_health_factor = None
        change_risk_factor = None
        change_comorbid_factor = None
        days_since_prev = None
        pct_change_health_score = None
        pct_change_health_factor = None
        pct_change_risk_factor = None
        pct_change_comorbid_factor = None

        if prev_survey:
            prev_survey_key = prev_survey['survey_key']
            prev_health_score = prev_survey['health_score']
            prev_health_factor = prev_survey['health_factor']
            prev_risk_factor = prev_survey['risk_factor']
            prev_comorbid_factor = prev_survey['comorbid_factor']
            prev_response_datetime = prev_survey['response_datetime']

            # Calculate changes
            change_health_score = health_score - prev_health_score if prev_health_score is not None else None
            change_health_factor = health_factor - prev_health_factor if prev_health_factor is not None else None
            change_risk_factor = risk_factor - prev_risk_factor if prev_risk_factor is not None else None
            change_comorbid_factor = comorbid_factor - prev_comorbid_factor if prev_comorbid_factor is not None else None

            # Calculate days since previous survey
            # Get current survey response_datetime first
            cur.execute(
                "SELECT response_datetime FROM survey.fact_survey WHERE survey_key = %s",
                (survey_key,)
            )
            current_response = cur.fetchone()
            if current_response and prev_response_datetime:
                days_since_prev = (current_response['response_datetime'] - prev_response_datetime).total_seconds() / 86400

            # Calculate percent changes
            if prev_health_score and prev_health_score != 0:
                pct_change_health_score = (change_health_score / prev_health_score) * 100
            if prev_health_factor and prev_health_factor != 0:
                pct_change_health_factor = (change_health_factor / prev_health_factor) * 100
            if prev_risk_factor and prev_risk_factor != 0:
                pct_change_risk_factor = (change_risk_factor / prev_risk_factor) * 100
            if prev_comorbid_factor and prev_comorbid_factor != 0:
                pct_change_comorbid_factor = (change_comorbid_factor / prev_comorbid_factor) * 100

        # Update fact_survey with new scores and metrics
        cur.execute(
            """
            UPDATE survey.fact_survey
            SET health_factor = %s,
                risk_factor = %s,
                comorbid_factor = %s,
                health_score = %s,
                last_scored_datetime = NOW(),
                survey_date_key = (SELECT date_key FROM survey.v_dim_date WHERE date_actual = CURRENT_DATE),
                prev_survey_key = %s,
                prev_health_score = %s,
                prev_health_factor = %s,
                prev_risk_factor = %s,
                prev_comorbid_factor = %s,
                prev_response_datetime = %s,
                change_health_score = %s,
                change_health_factor = %s,
                change_risk_factor = %s,
                change_comorbid_factor = %s,
                days_since_prev_survey = %s,
                pct_change_health_score = %s,
                pct_change_health_factor = %s,
                pct_change_risk_factor = %s,
                pct_change_comorbid_factor = %s
            WHERE survey_key = %s
              AND (
                    (%s IS NOT NULL AND user_key = %s)
                 OR (%s IS NOT NULL AND anonymous_id = %s)
              );
            """,
            (
                health_factor,
                risk_factor,
                comorbid_factor,
                health_score,
                prev_survey_key,
                prev_health_score,
                prev_health_factor,
                prev_risk_factor,
                prev_comorbid_factor,
                prev_response_datetime,
                change_health_score,
                change_health_factor,
                change_risk_factor,
                change_comorbid_factor,
                days_since_prev,
                pct_change_health_score,
                pct_change_health_factor,
                pct_change_risk_factor,
                pct_change_comorbid_factor,
                survey_key,
                user_key, user_key,
                anonymous_id, anonymous_id
            )
        )
        conn.commit()

def update_survey_scores(
    survey_key: int,
    health_factor: float,
    risk_factor: float,
    comorbid_factor: float,
    health_score: float,
    user_key: Optional[int] = None,
    anonymous_id: Optional[str] = None
) -> None:
    """
    Compatibility wrapper used by older callers.
    """
    return save_survey_scores(
        survey_key,
        health_factor,
        risk_factor,
        comorbid_factor,
        health_score,
        user_key,
        anonymous_id
    )

# ============================================================================
# Model Tracking Functions for consumermodel schema
# ============================================================================

def get_active_model_version() -> Optional[str]:
    """
    Get the currently active (production) model version name.
    
    Returns:
        version_name (e.g., 'v0.1.0') if found, None otherwise
    """
    try:
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT version_name FROM consumermodel.model_versions WHERE is_active = TRUE LIMIT 1"
            )
            row = cur.fetchone()
            return row[0] if row else None
    except Exception as e:
        logger.error(f"⚠️  ERROR getting active model version: {e}")
        return None

def get_model_version_id(version_name: str) -> Optional[int]:
    """
    Get the version_id for a given model version name.
    
    Args:
        version_name: Model version (e.g., 'v0.1.0', 'v0.2.0')
        
    Returns:
        version_id if found, None otherwise
    """
    try:
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT version_id FROM consumermodel.model_versions WHERE version_name = %s",
                (version_name,)
            )
            row = cur.fetchone()
            return row[0] if row else None
    except Exception as e:
        logger.error(f"⚠️  ERROR getting model version_id for {version_name}: {e}")
        return None

def get_parameter_defaults(version_name: str) -> Optional[Dict[str, Any]]:
    """
    Get the default parameters for a given model version from parameter_defaults JSONB column.
    
    Args:
        version_name: Model version (e.g., 'v0.1.0', 'v0.2.0')
        
    Returns:
        Dict with default parameters (e.g., {'alpha': 0.1, 'beta': 5.77, 'gamma': 2.78})
        None if version not found or no parameter_defaults set
    """
    try:
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT parameter_defaults FROM consumermodel.model_versions WHERE version_name = %s",
                (version_name,)
            )
            row = cur.fetchone()
            if row and row[0]:
                return row[0]  # PostgreSQL returns JSONB as Python dict
            return None
    except Exception as e:
        logger.error(f"⚠️  ERROR getting parameter defaults for {version_name}: {e}")
        return None

def get_active_parameter_set(version_id: int) -> Optional[int]:
    """
    Get the production parameter_id for a given model version.
    
    Args:
        version_id: Model version identifier
        
    Returns:
        parameter_id if found, None otherwise
    """
    try:
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT parameter_id 
                FROM consumermodel.global_parameters 
                WHERE version_id = %s AND is_production = TRUE
                LIMIT 1
                """,
                (version_id,)
            )
            row = cur.fetchone()
            return row[0] if row else None
    except Exception as e:
        logger.error(f"⚠️  ERROR getting active parameter set for version {version_id}: {e}")
        return None

def save_model_output(
    version_name: str,
    survey_key: int,
    age_years: float,
    health_factor: float,
    risk_factor: float,
    comorbidity_factor: float,
    a_coefficient: float,
    b_coefficient: float,
    c_coefficient: float,
    vertex_age: float,
    vertex_height: float,
    discriminant: float,
    root_1: Optional[float],
    root_2: Optional[float],
    health_score: float,
    is_valid: bool = True,
    validation_errors: Optional[List[str]] = None,
    notes: Optional[str] = None,
    parameter_id: Optional[int] = None,
    health_factor_normalized: Optional[float] = None,
    risk_factor_normalized: Optional[float] = None,
    comorbidity_factor_normalized: Optional[float] = None,
    is_production: bool = False
) -> Optional[int]:
    """
    Save model output to consumermodel.model_outputs table.
    
    This captures all diagnostic information needed to validate model performance,
    tune parameters, and compare versions.
    
    Args:
        version_name: Model version (e.g., 'v0.1.0', 'v0.2.0')
        survey_key: Survey identifier
        age_years: User's age in years
        health_factor: Raw health factor (H)
        risk_factor: Raw risk factor (R) 
        comorbidity_factor: Raw comorbidity factor (C)
        a_coefficient: Quadratic coefficient (ax²)
        b_coefficient: Linear coefficient (bx)
        c_coefficient: Constant term (c)
        vertex_age: Peak age (h = -b/(2a))
        vertex_height: Peak magnitude (k)
        discriminant: b² - 4ac
        root_1: First root (where health score = 0)
        root_2: Second root (where health score = 0)
        health_score: Final calculated health score
        is_valid: Whether output passes validation
        validation_errors: List of validation error messages
        notes: Additional notes about calculation
        parameter_id: Reference to parameter set used (if applicable)
        health_factor_normalized: Normalized H (for v0.2.0+)
        risk_factor_normalized: Normalized R (for v0.2.0+)
        comorbidity_factor_normalized: Normalized C (for v0.2.0+)
        is_production: Mark this as the production score (updates survey.fact_survey via trigger)
        
    Returns:
        output_id if successful, None otherwise
    """
    try:
        version_id = get_model_version_id(version_name)
        if version_id is None:
            logger.warning(f"⚠️  WARNING: Model version '{version_name}' not found in database")
            logger.debug(f"   Skipping model output save. Please run migration 003_create_consumermodel_schema.sql")
            return None
        
        # If no parameter_id provided, try to get the production one
        if parameter_id is None:
            parameter_id = get_active_parameter_set(version_id)
        
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO consumermodel.model_outputs (
                    version_id,
                    parameter_id,
                    survey_key,
                    age,
                    health_factor,
                    risk_factor,
                    comorbidity_factor,
                    health_factor_normalized,
                    risk_factor_normalized,
                    comorbidity_factor_normalized,
                    a_coefficient,
                    b_coefficient,
                    c_coefficient,
                    vertex_age,
                    vertex_height,
                    discriminant,
                    root_1,
                    root_2,
                    health_score,
                    is_valid,
                    validation_errors,
                    notes,
                    is_production_score
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                RETURNING output_id
                """,
                (
                    version_id,
                    parameter_id,
                    str(survey_key),  # Convert to string for survey_key column
                    age_years,
                    health_factor,
                    risk_factor,
                    comorbidity_factor,
                    health_factor_normalized,
                    risk_factor_normalized,
                    comorbidity_factor_normalized,
                    a_coefficient,
                    b_coefficient,
                    c_coefficient,
                    vertex_age,
                    vertex_height,
                    discriminant,
                    root_1,
                    root_2,
                    health_score,
                    is_valid,
                    validation_errors,
                    notes,
                    is_production
                )
            )
            output_id = cur.fetchone()[0]
            conn.commit()
            
            status = "PRODUCTION" if is_production else "TEST"
            logger.debug(f"✓ Saved {status} model output to consumermodel.model_outputs (output_id={output_id})")
            if is_production:
                logger.debug(f"  → Triggers will update survey.fact_survey.active_model_output_id automatically")
            
            return output_id
            
    except Exception as e:
        logger.error(f"⚠️  ERROR saving model output: {e}")
        logger.debug(f"   This is expected if consumermodel schema hasn't been created yet")
        return None

def save_calibration_experiment(
    version_name: str,
    experiment_name: str,
    experiment_type: str,
    alpha_range: Optional[List[float]] = None,
    beta_range: Optional[List[float]] = None,
    gamma_range: Optional[List[float]] = None,
    sample_size: Optional[int] = None,
    sample_criteria: Optional[str] = None,
    objective_function: Optional[str] = None,
    objective_weights: Optional[Dict] = None,
    constraints: Optional[Dict] = None,
    best_parameters: Optional[Dict] = None,
    best_score: Optional[float] = None,
    total_combinations_tested: Optional[int] = None,
    execution_time_seconds: Optional[int] = None,
    notes: Optional[str] = None
) -> Optional[int]:
    """
    Save calibration experiment metadata to consumermodel.calibration_experiments.
    
    Args:
        version_name: Model version being calibrated
        experiment_name: Descriptive name for experiment
        experiment_type: Type of experiment ('grid_search', 'optimization', etc.)
        alpha_range: Alpha parameter range tested
        beta_range: Beta parameter range tested
        gamma_range: Gamma parameter range tested
        sample_size: Number of records tested
        sample_criteria: How test set was selected
        objective_function: Loss function formula
        objective_weights: Weights for composite loss
        constraints: Acceptance criteria
        best_parameters: Best parameter combination found
        best_score: Best objective function score
        total_combinations_tested: Total parameter combinations evaluated
        execution_time_seconds: Experiment runtime
        notes: Additional notes
        
    Returns:
        experiment_id if successful, None otherwise
    """
    try:
        version_id = get_model_version_id(version_name)
        if version_id is None:
            logger.warning(f"⚠️  WARNING: Model version '{version_name}' not found in database")
            return None
        
        from datetime import date
        
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO consumermodel.calibration_experiments (
                    version_id,
                    experiment_name,
                    experiment_date,
                    experiment_type,
                    alpha_range,
                    beta_range,
                    gamma_range,
                    sample_size,
                    sample_criteria,
                    objective_function,
                    objective_weights,
                    constraints,
                    best_parameters,
                    best_score,
                    total_combinations_tested,
                    execution_time_seconds,
                    notes
                )
                VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                RETURNING experiment_id
                """,
                (
                    version_id,
                    experiment_name,
                    date.today(),
                    experiment_type,
                    alpha_range,
                    beta_range,
                    gamma_range,
                    sample_size,
                    sample_criteria,
                    objective_function,
                    psycopg2.extras.Json(objective_weights) if objective_weights else None,
                    psycopg2.extras.Json(constraints) if constraints else None,
                    psycopg2.extras.Json(best_parameters) if best_parameters else None,
                    best_score,
                    total_combinations_tested,
                    execution_time_seconds,
                    notes
                )
            )
            experiment_id = cur.fetchone()[0]
            conn.commit()
            
            logger.debug(f"✓ Saved calibration experiment (experiment_id={experiment_id})")
            return experiment_id
            
    except Exception as e:
        logger.error(f"⚠️  ERROR saving calibration experiment: {e}")
        return None

def promote_model_output_to_production(output_id: int) -> bool:
    """
    Promote a model output to production status.
    
    This marks the output as is_production_score=TRUE, which triggers:
    1. Clearing production flag from other outputs for same survey
    2. Updating survey.fact_survey with these scores
    3. Setting survey.fact_survey.active_model_output_id reference
    
    Args:
        output_id: The model_output.output_id to promote
        
    Returns:
        True if successful, False otherwise
        
    Example:
        # Test v0.2.0 on survey
        result = compute_health_score(survey_key=123, user_key=456, version='v0.2.0')
        output_id = result['_output_id']
        
        # If satisfied with results, promote to production
        promote_model_output_to_production(output_id)
        # → survey.fact_survey now has v0.2.0 scores
    """
    try:
        with get_connection() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT consumermodel.promote_to_production(%s)",
                (output_id,)
            )
            result = cur.fetchone()
            conn.commit()
            
            if result and result[0]:
                logger.debug(f"✅ Promoted output_id={output_id} to production")
                logger.debug(f"   → survey.fact_survey updated automatically via triggers")
                return True
            else:
                logger.error(f"❌ Failed to promote output_id={output_id}")
                return False
                
    except Exception as e:
        logger.error(f"❌ ERROR promoting model output: {e}")
        return False

def check_model_data_integrity() -> List[Dict[str, Any]]:
    """
    Check for data consistency issues between survey and consumermodel schemas.
    
    Returns:
        List of integrity issues found, empty list if all OK
        
    Example:
        issues = check_model_data_integrity()
        if issues:
            for issue in issues:
                print(f"{issue['issue_type']}: {issue['description']}")
    """
    try:
        with get_connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT * FROM consumermodel.check_data_integrity()")
            issues = cur.fetchall()
            
            if issues:
                logger.warning(f"⚠️  Found {len(issues)} data integrity issue(s):")
                for issue in issues:
                    logger.debug(f"   [{issue['issue_type']}] survey_key={issue['survey_key']}: {issue['description']}")
            else:
                logger.debug(f"✅ No data integrity issues found")
            
            return [dict(issue) for issue in issues]
            
    except Exception as e:
        logger.error(f"❌ ERROR checking data integrity: {e}")
        return []


def save_latent_factors(
    survey_key: int,
    user_key: int,
    output_id: int,
    version_name: str,
    age_days: int,
    age_years: float,
    # Health factor components
    h_components: Dict[str, float],
    # Risk factor components  
    r_components: Dict[str, float],
    # Comorbidity factor components
    c_components: Dict[str, float],
    # Condition keys
    personal_condition_keys: List[int] = None,
    family_condition_keys: List[int] = None,
    notes: str = None
) -> Optional[int]:
    """
    Save detailed latent factor component values to consumermodel.latent_factors table.
    
    This enables tracking what drives changes in health scores over time, so consumers
    can see which specific factors improved or declined.
    
    Args:
        survey_key: Survey identifier
        user_key: User identifier (denormalized for fast user queries)
        output_id: Model output ID (from save_model_output)
        version_name: Model version ('v0.1.0', 'v0.2.0', etc.)
        age_days: Age in days
        age_years: Age in years
        h_components: Dict of health component values:
            - 'socioeconomic', 'socioeconomic_income', 'socioeconomic_finance'
            - 'education'
            - 'physical_activity', 'physical_activity_frequency', 'physical_activity_amount'
            - 'sleep', 'sleep_hours', 'sleep_quality'
            - 'nutrition'
            - 'immune', 'immune_vaccination', 'immune_perceived'
            - 'perceived_wellness'
            - 'mental_health'
            - 'total' (overall H)
        r_components: Dict of risk component values:
            - 'smoking', 'smoking_frequency', 'smoking_amount', 'smoking_gbd_weight'
            - 'alcohol', 'alcohol_frequency', 'alcohol_amount', 'alcohol_gbd_weight'
            - 'drugs', 'drugs_gbd_weight'
            - 'bmi', 'bmi_value', 'bmi_gbd_weight'
            - 'physical_inactivity', 'physical_inactivity_gbd_weight'
            - 'diet', 'diet_gbd_weight'
            - 'high_bp', 'high_bp_gbd_weight'
            - 'high_cholesterol', 'high_cholesterol_gbd_weight'
            - 'high_glucose', 'high_glucose_gbd_weight'
            - 'total' (overall R)
            - 'behavioral_subtotal', 'clinical_subtotal'
        c_components: Dict of comorbidity component values:
            - 'personal_charlson_raw', 'personal_count'
            - 'family_charlson_raw', 'family_count'
            - 'total' (overall C), 'raw_charlson'
        personal_condition_keys: List of condition_key values for personal conditions
        family_condition_keys: List of condition_key values for family history
        notes: Optional notes
        
    Returns:
        latent_factor_id if successful, None otherwise
    """
    try:
        with get_connection() as conn, conn.cursor() as cur:
            # Get version_id
            version_id = get_model_version_id(version_name)
            if version_id is None:
                logger.error(f"❌ ERROR: Version {version_name} not found")
                return None
            
            sql = """
            INSERT INTO consumermodel.latent_factors (
                survey_key, user_key, output_id, version_id, age_days, age_years, model_version,
                
                -- Health components
                h_socioeconomic, h_socioeconomic_income, h_socioeconomic_finance,
                h_education,
                h_physical_activity, h_physical_activity_frequency, h_physical_activity_amount,
                h_sleep, h_sleep_hours, h_sleep_quality,
                h_nutrition,
                h_immune, h_immune_vaccination, h_immune_allergy,
                h_perceived_wellness,
                h_mental_health,
                h_total,
                
                -- Risk components
                r_smoking, r_smoking_frequency, r_smoking_amount, r_smoking_gbd_weight,
                r_alcohol, r_alcohol_frequency, r_alcohol_amount, r_alcohol_gbd_weight,
                r_drugs, r_drugs_gbd_weight,
                r_bmi, r_bmi_value, r_bmi_gbd_weight,
                r_physical_inactivity, r_physical_inactivity_gbd_weight,
                r_diet, r_diet_gbd_weight,
                r_high_bp, r_high_bp_gbd_weight,
                r_high_cholesterol, r_high_cholesterol_gbd_weight,
                r_high_glucose, r_high_glucose_gbd_weight,
                r_total, r_behavioral_subtotal, r_clinical_subtotal,
                
                -- Comorbidity components
                c_personal_charlson_raw, c_personal_count,
                c_family_charlson_raw, c_family_count,
                c_total, c_raw_charlson,
                
                -- Metadata
                personal_condition_keys, family_condition_keys, notes
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s,
                -- Health (17 fields)
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                -- Risk (26 fields)
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s,
                -- Comorbidity (6 fields)
                %s, %s, %s, %s, %s, %s,
                -- Metadata (3 fields)
                %s, %s, %s
            )
            RETURNING latent_factor_id;
            """
            
            # Build parameter tuple
            params = (
                str(survey_key), user_key, output_id, version_id, age_days, age_years, version_name,
                
                # Health components
                h_components.get('socioeconomic'), h_components.get('socioeconomic_income'), h_components.get('socioeconomic_finance'),
                h_components.get('education'),
                h_components.get('physical_activity'), h_components.get('physical_activity_frequency'), h_components.get('physical_activity_amount'),
                h_components.get('sleep'), h_components.get('sleep_hours'), h_components.get('sleep_quality'),
                h_components.get('nutrition'),
                h_components.get('immune'), h_components.get('immune_vaccination'), h_components.get('immune_allergy'),
                h_components.get('perceived_wellness'),
                h_components.get('mental_health'),
                h_components.get('total'),
                
                # Risk components
                r_components.get('smoking'), r_components.get('smoking_frequency'), r_components.get('smoking_amount'), r_components.get('smoking_gbd_weight'),
                r_components.get('alcohol'), r_components.get('alcohol_frequency'), r_components.get('alcohol_amount'), r_components.get('alcohol_gbd_weight'),
                r_components.get('drugs'), r_components.get('drugs_gbd_weight'),
                r_components.get('bmi'), r_components.get('bmi_value'), r_components.get('bmi_gbd_weight'),
                r_components.get('physical_inactivity'), r_components.get('physical_inactivity_gbd_weight'),
                r_components.get('diet'), r_components.get('diet_gbd_weight'),
                r_components.get('high_bp'), r_components.get('high_bp_gbd_weight'),
                r_components.get('high_cholesterol'), r_components.get('high_cholesterol_gbd_weight'),
                r_components.get('high_glucose'), r_components.get('high_glucose_gbd_weight'),
                r_components.get('total'), r_components.get('behavioral_subtotal'), r_components.get('clinical_subtotal'),
                
                # Comorbidity components
                c_components.get('personal_charlson_raw'), c_components.get('personal_count'),
                c_components.get('family_charlson_raw'), c_components.get('family_count'),
                c_components.get('total'), c_components.get('raw_charlson'),
                
                # Metadata
                personal_condition_keys or [],
                family_condition_keys or [],
                notes
            )
            
            logger.debug(f"  DEBUG: params length = {len(params)}")
            
            # Count placeholders in SQL
            placeholder_count = sql.count('%s')
            logger.debug(f"  DEBUG: SQL has {placeholder_count} placeholders (%s)")
            
            if placeholder_count != len(params):
                logger.error(f"  ❌ MISMATCH: SQL expects {placeholder_count} params but got {len(params)}")
                return None
            
            logger.debug(f"  DEBUG: Executing SQL insert...")
            cur.execute(sql, params)
            
            logger.debug(f"  DEBUG: Fetching returned latent_factor_id...")
            result = cur.fetchone()
            if not result:
                logger.error(f"  ❌ ERROR: No result returned from INSERT")
                return None
                
            latent_factor_id = result[0]
            logger.debug(f"  DEBUG: Got latent_factor_id = {latent_factor_id}")
            conn.commit()
            
            logger.debug(f"✅ Saved latent factors (id={latent_factor_id}) for output_id={output_id}")
            return latent_factor_id
            
    except Exception as e:
        logger.error(f"❌ ERROR saving latent factors: {e}")
        return None