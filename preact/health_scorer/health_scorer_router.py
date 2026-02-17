# preact/health_scorer/health_scorer_router.py
"""
Health Scorer Version Router

This module provides a unified interface for computing health scores across different
model versions. It automatically routes to the appropriate implementation based on:
  1. Explicit version parameter
  2. Active model version from database
  3. User-specific version override (future)

Supported versions:
  - v0.1.0: Original implementation with unbounded factors
  - v0.2.0: Redesigned implementation with normalized factors [0,1]

Usage:
    from preact.health_scorer import compute_health_score
    
    # Use active production version
    result = compute_health_score(survey_key=123, user_key=456)
    
    # Test specific version
    result = compute_health_score(survey_key=123, user_key=456, version='v0.2.0')
    
    # Anonymous user
    result = compute_health_score(survey_key=789, anonymous_id='abc-def-123')
"""
from typing import Dict, Any, Optional
from .db import get_active_model_version

# Import version-specific implementations
from .v010 import health_scorer as health_scorer_v010
from .v020 import health_scorer as health_scorer_v020


def compute_health_score(
    survey_key: int,
    user_key: Optional[int] = None,
    anonymous_id: Optional[str] = None,
    version: Optional[str] = None
) -> Dict[str, Any]:
    """
    Compute health score using specified or active model version.
    
    Args:
        survey_key: Survey identifier
        user_key: User identifier (for registered users)
        anonymous_id: Anonymous session ID (for guest users)
        version: Model version to use (e.g., 'v0.1.0', 'v0.2.0')
                 If None, uses active production version from database
    
    Returns:
        Dict with health score results, including:
          - health_score: Final computed health score
          - health_factor: Health factor value (H)
          - risk_factor: Risk factor value (R)
          - comorbidity_factor: Comorbidity factor value (C)
          - vertex_age: Peak age (h)
          - vertex_height: Peak magnitude (k)
          - discriminant: b² - 4ac
          - root_1, root_2: Roots of parabola (if real)
          - metadata: Model version, parameters, etc.
    
    Raises:
        ValueError: If version is invalid or not supported
    """
    print(f"\n{'='*80}")
    print(f"HEALTH SCORE COMPUTATION - Version Router")
    print(f"{'='*80}")
    
    # Determine which version to use
    if version is None:
        version = get_active_model_version()
        if version is None:
            # Fallback to v0.1.0 if no active version set
            version = 'v0.1.0'
            print(f"⚠️  No active model version found in database, defaulting to {version}")
        else:
            print(f"✓ Using active production version: {version}")
    else:
        print(f"✓ Using explicitly requested version: {version}")
    
    # Route to appropriate implementation
    if version == 'v0.1.0':
        print(f"\n→ Routing to v0.1.0 implementation (unbounded factors)")
        return health_scorer_v010.compute_overall_health_score(
            survey_key=survey_key,
            user_key=user_key,
            anonymous_id=anonymous_id
        )
    
    elif version == 'v0.2.0':
        print(f"\n→ Routing to v0.2.0 implementation (normalized factors [0,1])")
        return health_scorer_v020.compute_overall_health_score(
            survey_key=survey_key,
            user_key=user_key,
            anonymous_id=anonymous_id
        )
    
    else:
        raise ValueError(
            f"Unsupported model version: {version}. "
            f"Supported versions: v0.1.0, v0.2.0"
        )


def get_available_versions() -> list:
    """
    Get list of available model versions.
    
    Returns:
        List of version strings (e.g., ['v0.1.0', 'v0.2.0'])
    """
    return ['v0.1.0', 'v0.2.0']


def get_version_info(version: str) -> Dict[str, Any]:
    """
    Get metadata about a specific model version.
    
    Args:
        version: Version string (e.g., 'v0.1.0')
    
    Returns:
        Dict with version metadata:
          - version: Version string
          - description: Human-readable description
          - factors_normalized: Whether factors are in [0,1] range
          - implementation_module: Python module path
          - release_date: Release date (if available)
    
    Raises:
        ValueError: If version is not supported
    """
    version_metadata = {
        'v0.1.0': {
            'version': 'v0.1.0',
            'description': 'Original implementation with unbounded factors',
            'factors_normalized': False,
            'implementation_module': 'preact.health_scorer.v010.health_scorer',
            'release_date': '2025-01-01',
            'notes': 'Uses raw factor values with baseline × modifier structure'
        },
        'v0.2.0': {
            'version': 'v0.2.0',
            'description': 'Redesigned implementation with normalized factors',
            'factors_normalized': True,
            'implementation_module': 'preact.health_scorer.v020.health_scorer',
            'release_date': '2025-02-14',
            'notes': 'Normalizes H, R, C to [0,1] range for improved interpretability'
        }
    }
    
    if version not in version_metadata:
        raise ValueError(
            f"Unknown version: {version}. "
            f"Available versions: {list(version_metadata.keys())}"
        )
    
    return version_metadata[version]
