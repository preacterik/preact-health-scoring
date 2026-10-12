"""
Health Scorer Router - Programmatic Version Management

This module provides a smart routing mechanism to automatically select and invoke
the appropriate health scoring function based on model version configuration.

Benefits:
- Single entry point for all health score calculations
- No need to remember which function to call for which version
- Version tracking happens automatically
- Easy to add new model versions without changing calling code
- Configuration-driven version selection

Usage:
    from health_scorer_router import compute_health_score
    
    # Automatically uses the active model version
    result = compute_health_score(survey_key, user_key)
    
    # Or explicitly specify a version
    result = compute_health_score(survey_key, user_key, version='v0.2.0')
"""

from typing import Any, Dict, Optional
from .db import get_active_model_version, get_model_version_id, get_parameter_defaults


# Version registry: Maps version names to their implementation functions
_VERSION_REGISTRY = {}


def register_version(version_name: str):
    """
    Decorator to register a health scoring function for a specific model version.
    
    Usage:
        @register_version('v0.1.0')
        def my_scorer(survey_key, user_key, **kwargs):
            ...
    """
    def decorator(func):
        _VERSION_REGISTRY[version_name] = func
        return func
    return decorator


def compute_health_score(
    survey_key: int,
    user_key: int,
    version: Optional[str] = None,
    is_production: bool = True,
    **kwargs
) -> Dict[str, Any]:
    """
    Compute health score using the specified model version (or active version if not specified).
    
    This function automatically routes to the appropriate health scoring implementation
    based on the model version. It handles version lookup, parameter passing, and
    ensures consistent tracking across all versions.
    
    Args:
        survey_key: Survey identifier
        user_key: User identifier
        version: Explicit model version to use (e.g., 'v0.1.0', 'v0.2.0').
                 If None, uses the active (production) version from database.
        is_production: If True, marks this output as production and updates survey.fact_survey.
                      If False, saves as test output for comparison/analysis.
        **kwargs: Additional parameters to pass to the version-specific scorer
                  (e.g., alpha, beta, gamma for v0.2.0)
    
    Returns:
        Dict with health scoring results. Structure varies by version but typically includes:
        - health_factor: Health component
        - risk_factor: Risk component
        - comorbid_factor: Comorbidity component
        - health_score: Final health score
        - _model_version: Version used
        - _version_id: Database version_id
        - _output_id: Model output ID (for promotion/tracking)
        - _is_production: Whether this is marked as production
        - Additional version-specific fields
    
    Raises:
        ValueError: If version not found or not registered
        
    Examples:
        # Use active version as production (default)
        result = compute_health_score(survey_key=123, user_key=456)
        # → Updates survey.fact_survey immediately
        
        # Test v0.2.0 without affecting production
        result = compute_health_score(
            survey_key=123, 
            user_key=456, 
            version='v0.2.0',
            is_production=False  # Test mode
        )
        # → Saves diagnostics but doesn't update survey.fact_survey
        
        # If test looks good, promote it later:
        from preact.health_scorer.db import promote_model_output_to_production
        promote_model_output_to_production(result['_output_id'])
        
        # Pass version-specific parameters
        result = compute_health_score(
            survey_key=123, 
            user_key=456, 
            version='v0.2.0',
            is_production=True,
            alpha=0.5,
            beta=2.0,
            gamma=5.0
        )
    """
    # Determine which version to use
    if version is None:
        version = get_active_model_version()
        if version is None:
            version = 'v0.1.0'  # Default if no active version set
    
    # Validate version exists in database
    version_id = get_model_version_id(version)
    if version_id is None:
        raise ValueError(
            f"Model version '{version}' not found in database. "
            f"Please run migration 003_create_consumermodel_schema.sql or specify a valid version."
        )
    
    # Look up the implementation function
    if version not in _VERSION_REGISTRY:
        raise ValueError(
            f"Model version '{version}' is not registered. "
            f"Available versions: {list(_VERSION_REGISTRY.keys())}"
        )
    
    scorer_func = _VERSION_REGISTRY[version]
    
    # Pass is_production flag to scorer
    kwargs['is_production'] = is_production
    
    # Call the version-specific scorer
    result = scorer_func(survey_key, user_key, **kwargs)
    
    # Add version metadata to result
    result['_model_version'] = version
    result['_version_id'] = version_id
    result['_is_production'] = is_production
    
    return result


# ============================================================================
# Register Available Versions
# ============================================================================

# Import and register v0.1.0 (original implementation)
try:
    from .v010.health_scorer import compute_overall_health_score
    
    @register_version('v0.1.0')
    def _compute_v010(survey_key: int, user_key: int, **kwargs) -> Dict[str, Any]:
        """v0.1.0: Original quadratic model with raw factors (no normalization)"""
        return compute_overall_health_score(
            survey_key, user_key, is_production=kwargs.get('is_production', True)
        )

except ImportError as e:
    import warnings
    warnings.warn(f"Could not register v0.1.0: {e}")


# Import and register v0.2.0 (redesigned factors)
try:
    from .v020.health_scorer import compute_overall_health_score as compute_v020
    
    @register_version('v0.2.0')
    def _compute_v020(survey_key: int, user_key: int, **kwargs) -> Dict[str, Any]:
        """v0.2.0: Quadratic model with normalized factors [0,1]"""
        # Try to load defaults from database parameter_defaults
        defaults = get_parameter_defaults('v0.2.0')
        
        # Use database defaults if available, otherwise use hardcoded defaults
        if defaults:
            default_alpha = defaults.get('alpha', 0.001)
            default_beta = defaults.get('beta', 10.0)
            default_gamma = defaults.get('gamma', 0.0)
        else:
            default_alpha = 0.001
            default_beta = 10.0
            default_gamma = 0.0
        
        # v0.2.0 accepts alpha, beta, gamma parameters (kwargs override defaults)
        alpha = kwargs.get('alpha', default_alpha)
        beta = kwargs.get('beta', default_beta)
        gamma = kwargs.get('gamma', default_gamma)
        
        return compute_v020(
            survey_key,
            user_key,
            alpha=alpha,
            beta=beta,
            gamma=gamma,
            # compute_health_score always sets this; without it the scorer
            # defaults to production and test runs would overwrite real scores
            is_production=kwargs.get('is_production', True),
        )

except ImportError as e:
    import warnings
    warnings.warn(f"Could not register v0.2.0: {e}")


# ============================================================================
# Utility Functions
# ============================================================================

def list_available_versions() -> list[str]:
    """
    Get list of all registered model versions.
    
    Returns:
        List of version names (e.g., ['v0.1.0', 'v0.2.0'])
    """
    return sorted(_VERSION_REGISTRY.keys())


def get_version_info(version: str) -> Optional[Dict[str, Any]]:
    """
    Get information about a specific model version.
    
    Args:
        version: Version name (e.g., 'v0.1.0')
        
    Returns:
        Dict with version metadata from database, or None if not found
    """
    from .db import get_connection
    from psycopg2.extras import RealDictCursor
    
    try:
        with get_connection() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT 
                    version_id,
                    version_name,
                    version_date,
                    model_form,
                    model_equation,
                    description,
                    implementation_status,
                    is_active
                FROM consumermodel.model_versions
                WHERE version_name = %s
                """,
                (version,)
            )
            row = cur.fetchone()
            return dict(row) if row else None
    except Exception as e:
        import warnings
        warnings.warn(f"Error getting version info: {e}")
        return None


def set_active_version(version: str) -> bool:
    """
    Set a model version as the active (production) version.
    
    This deactivates all other versions and activates the specified one.
    
    Args:
        version: Version name to activate (e.g., 'v0.2.0')
        
    Returns:
        True if successful, False otherwise
    """
    from .db import get_connection
    
    try:
        with get_connection() as conn, conn.cursor() as cur:
            # Deactivate all versions
            cur.execute("UPDATE consumermodel.model_versions SET is_active = FALSE")
            
            # Activate the specified version
            cur.execute(
                "UPDATE consumermodel.model_versions SET is_active = TRUE WHERE version_name = %s",
                (version,)
            )
            
            if cur.rowcount == 0:
                import warnings
                warnings.warn(f"Version '{version}' not found in database")
                conn.rollback()
                return False
            
            conn.commit()
            return True
            
    except Exception as e:
        import warnings
        warnings.warn(f"Error setting active version: {e}")
        return False


# ============================================================================
# Example Usage
# ============================================================================

if __name__ == "__main__":
    print("\n=== Health Scorer Router Demo ===\n")
    
    print("Available versions:")
    for v in list_available_versions():
        info = get_version_info(v)
        status = "✓ ACTIVE" if info and info.get('is_active') else ""
        print(f"  - {v} {status}")
        if info:
            print(f"    {info.get('description', 'No description')}")
    
    print("\nExample usage:")
    print("  result = compute_health_score(survey_key=123, user_key=456)")
    print("  result = compute_health_score(survey_key=123, user_key=456, version='v0.2.0')")
    print("  result = compute_health_score(survey_key=123, user_key=456, version='v0.2.0', alpha=0.5, beta=2.0)")
