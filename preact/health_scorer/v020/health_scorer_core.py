from typing import Dict, Any, Optional
import math

def calculate_health_score(
    age: int,
    health_factor: float,
    risk_factor: float,
    comorbidity_factor: float,
    age_factor_params: Optional[Dict[str, float]] = None
) -> Dict[str, float]:
    """
    Calculate comprehensive normalized health score using redesigned v0.2.0 formula.
    
    This is a pure function (database-free) that implements the core scoring logic.
    
    Args:
        age: Current age in years
        health_factor: H ∈ [0,1] where 1 = optimal health assets
        risk_factor: R ∈ [0,1] where 1 = maximum risk burden
        comorbidity_factor: C ∈ [0,1] where 1 = maximum comorbidity burden
        age_factor_params: Optional dict with keys 'a', 'h', 'k' to override age factor
    
    Returns:
        Dict with:
            - health_score: S ∈ [0,1] final comprehensive score
            - age_factor: A ∈ [0,1] age-related decline
            - vertex_h: h (peak age)
            - vertex_k: k (peak score without age factor)
            - coefficient_a: a (parabola curvature)
    
    Formula:
    ========
    
    S = A · (H - R - C)
    
    Where:
    - S = health score ∈ [0,1]
    - A = age factor ∈ [0,1] (parabola representing age-related decline)
    - H = health factor ∈ [0,1] (normalized from 0-70 scale)
    - R = risk factor ∈ [0,1] (normalized risk burden)
    - C = comorbidity factor ∈ [0,1] (normalized Charlson index)
    
    Age Factor (parabola in vertex form):
    A(age) = a(age - h)^2 + k
    
    Where:
    - (h, k) = vertex coordinates (peak age, peak multiplier)
    - Default: h = 30, k = 1.0 (peak health at age 30)
    - a = -k / (100 - h)^2 = -1/(70^2) ≈ -0.000204
    - Ensures A(100) ≈ 0 (complete decline at age 100)
    - Age factor is clamped to [0,1]
    
    Normalization:
    =============
    
    Health factor: H = (health_factor_raw / 70)
    - health_factor_raw is sum of 7 components on 0-10 scale each
    - Max raw score = 70, normalized to [0,1]
    
    Risk factor: R ∈ [0,1] directly (already normalized in risk scorer)
    
    Comorbidity: C ∈ [0,1] directly (already normalized in comorbidity scorer)
    
    Final score: S = max(0, min(1, A · (H - R - C)))
    - Clamped to [0,1] to handle edge cases
    """
    print(f"\n=== DEBUG: calculate_health_score (v0.2.0) ===")
    print(f"  age = {age}")
    print(f"  health_factor (H) = {health_factor:.4f}")
    print(f"  risk_factor (R) = {risk_factor:.4f}")
    print(f"  comorbidity_factor (C) = {comorbidity_factor:.4f}")
    
    # Calculate age factor A(age) using parabola
    if age_factor_params:
        # Use custom parameters
        a = age_factor_params['a']
        h = age_factor_params['h']
        k = age_factor_params['k']
        print(f"  Using custom age factor params: a={a}, h={h}, k={k}")
    else:
        # Default parameters
        h = 30.0  # Peak age
        k = 1.0   # Peak multiplier (no age penalty at peak)
        
        # Calculate curvature to ensure A(100) ≈ 0
        denominator = (100.0 - h) ** 2
        a = -k / denominator
        print(f"  Using default age factor params: h={h}, k={k}, a={a:.6f}")
    
    # Calculate age factor: A(age) = a(age - h)^2 + k
    age_factor_raw = a * ((age - h) ** 2) + k
    
    # Clamp to [0, 1]
    age_factor = max(0.0, min(1.0, age_factor_raw))
    
    print(f"  Age factor (A) = {age_factor:.4f} (raw={age_factor_raw:.4f})")
    
    # Calculate base score before age adjustment
    base_score = health_factor - risk_factor - comorbidity_factor
    print(f"  Base score (H - R - C) = {base_score:.4f}")
    
    # Apply age factor
    health_score_raw = age_factor * base_score
    
    # Clamp to [0, 1]
    health_score = max(0.0, min(1.0, health_score_raw))
    
    print(f"  Health score (S) = {health_score:.4f} (raw={health_score_raw:.4f})")
    
    return {
        'health_score': health_score,
        'age_factor': age_factor,
        'vertex_h': h,
        'vertex_k': k,
        'coefficient_a': a,
        'base_score': base_score,  # Include for debugging
    }


def calculate_age_factor(age: int, h: float = 30.0, k: float = 1.0) -> float:
    """
    Calculate age factor A(age) using parabola in vertex form.
    
    Args:
        age: Current age in years
        h: Peak age (vertex x-coordinate), default 30
        k: Peak multiplier (vertex y-coordinate), default 1.0
    
    Returns:
        A ∈ [0,1] age multiplier
    
    Formula:
        A(age) = a(age - h)^2 + k
        where a = -k / (100 - h)^2
    """
    # Calculate curvature to ensure A(100) ≈ 0
    denominator = (100.0 - h) ** 2
    if denominator == 0:
        # Edge case: peak age is 100
        a = -0.01
    else:
        a = -k / denominator
    
    # Calculate age factor
    age_factor_raw = a * ((age - h) ** 2) + k
    
    # Clamp to [0, 1]
    age_factor = max(0.0, min(1.0, age_factor_raw))
    
    return age_factor


def normalize_health_factor(health_factor_raw: float, max_score: float = 70.0) -> float:
    """
    Normalize health factor from raw scale to [0,1].
    
    Args:
        health_factor_raw: Raw health factor (sum of 7 components, each 0-10)
        max_score: Maximum possible raw score, default 70
    
    Returns:
        H ∈ [0,1]
    """
    return max(0.0, min(1.0, health_factor_raw / max_score))


def project_health_trajectory(
    current_age: int,
    health_factor: float,
    risk_factor: float,
    comorbidity_factor: float,
    start_age: int = 0,
    end_age: int = 100,
    step: int = 5
) -> list:
    """
    Project health score trajectory from start_age to end_age.
    
    Useful for visualizing how health score changes with age given current factors.
    
    Args:
        current_age: Current age
        health_factor: H ∈ [0,1]
        risk_factor: R ∈ [0,1]
        comorbidity_factor: C ∈ [0,1]
        start_age: Starting age for projection, default 0
        end_age: Ending age for projection, default 100
        step: Age increment, default 5
    
    Returns:
        List of dicts with keys: age, health_score, age_factor
    """
    trajectory = []
    
    for age in range(start_age, end_age + 1, step):
        result = calculate_health_score(
            age=age,
            health_factor=health_factor,
            risk_factor=risk_factor,
            comorbidity_factor=comorbidity_factor
        )
        
        trajectory.append({
            'age': age,
            'health_score': result['health_score'],
            'age_factor': result['age_factor']
        })
    
    return trajectory


def calculate_health_age(
    chronological_age: int,
    health_score: float,
    reference_health_factor: float = 0.7,
    reference_risk_factor: float = 0.2,
    reference_comorbidity_factor: float = 0.1
) -> float:
    """
    Calculate "health age" - the age at which a person with reference factors
    would have the same health score.
    
    This gives an intuitive measure: "Your health age is X" means your health score
    matches that of an average X-year-old.
    
    Args:
        chronological_age: Actual age in years
        health_score: Current health score S ∈ [0,1]
        reference_health_factor: H for average person, default 0.7
        reference_risk_factor: R for average person, default 0.2
        reference_comorbidity_factor: C for average person, default 0.1
    
    Returns:
        Health age (may be < or > chronological age)
    
    Algorithm:
        1. Calculate base score for reference person: base = H - R - C
        2. Solve for age where A(age) * base = health_score
        3. A(age) = health_score / base
        4. Invert parabola: age = h ± sqrt((A - k) / a)
    """
    # Calculate reference base score
    base_score = reference_health_factor - reference_risk_factor - reference_comorbidity_factor
    
    if base_score <= 0:
        # Invalid reference factors
        return chronological_age
    
    # Calculate required age factor
    required_age_factor = health_score / base_score
    
    # Clamp to [0, 1]
    required_age_factor = max(0.0, min(1.0, required_age_factor))
    
    # Parabola parameters (default)
    h = 30.0
    k = 1.0
    a = -k / ((100.0 - h) ** 2)
    
    # Solve A(age) = required_age_factor for age
    # a(age - h)^2 + k = required_age_factor
    # (age - h)^2 = (required_age_factor - k) / a
    # age = h ± sqrt((required_age_factor - k) / a)
    
    discriminant = (required_age_factor - k) / a
    
    if discriminant < 0:
        # No real solution (required age factor > k)
        # This means health score is better than reference at peak age
        return h  # Return peak age as health age
    
    # Take the positive root (age > h for declining health)
    age_offset = math.sqrt(discriminant)
    
    # Choose the root based on whether we're before or after peak
    if chronological_age < h:
        # Before peak - use negative offset
        health_age = h - age_offset
    else:
        # After peak - use positive offset
        health_age = h + age_offset
    
    # Clamp to reasonable range [0, 120]
    health_age = max(0.0, min(120.0, health_age))
    
    return health_age


def calculate_health_delta(
    chronological_age: int,
    health_score: float,
    reference_health_factor: float = 0.7,
    reference_risk_factor: float = 0.2,
    reference_comorbidity_factor: float = 0.1
) -> float:
    """
    Calculate health age delta (health age - chronological age).
    
    Positive delta means your health is worse than average for your age.
    Negative delta means your health is better than average for your age.
    
    Args:
        chronological_age: Actual age in years
        health_score: Current health score S ∈ [0,1]
        reference_health_factor: H for average person, default 0.7
        reference_risk_factor: R for average person, default 0.2
        reference_comorbidity_factor: C for average person, default 0.1
    
    Returns:
        Health age delta in years
    """
    health_age = calculate_health_age(
        chronological_age,
        health_score,
        reference_health_factor,
        reference_risk_factor,
        reference_comorbidity_factor
    )
    
    return health_age - chronological_age


# Helper functions for interpretation

def categorize_health_score(health_score: float) -> str:
    """
    Categorize health score into qualitative bands.
    
    Args:
        health_score: S ∈ [0,1]
    
    Returns:
        Category string
    """
    if health_score >= 0.8:
        return "Excellent"
    elif health_score >= 0.6:
        return "Good"
    elif health_score >= 0.4:
        return "Fair"
    elif health_score >= 0.2:
        return "Poor"
    else:
        return "Very Poor"


def interpret_health_delta(health_delta: float) -> str:
    """
    Interpret health age delta.
    
    Args:
        health_delta: Health age - chronological age
    
    Returns:
        Interpretation string
    """
    if health_delta <= -10:
        return "Significantly younger than chronological age"
    elif health_delta <= -5:
        return "Moderately younger than chronological age"
    elif health_delta < -1:
        return "Slightly younger than chronological age"
    elif health_delta <= 1:
        return "Approximately matches chronological age"
    elif health_delta < 5:
        return "Slightly older than chronological age"
    elif health_delta < 10:
        return "Moderately older than chronological age"
    else:
        return "Significantly older than chronological age"
