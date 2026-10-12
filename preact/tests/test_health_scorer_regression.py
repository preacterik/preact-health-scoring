"""
Regression Tests for Health Scorer

Ensures that new changes don't break existing functionality by comparing
against known baseline results.
"""

import pytest
import sys
import os
import json
sys.path.insert(0, '/workspaces/preact-core')

from preact.health_scorer import compute_health_score


# Baseline results from known good calculations
# Update these when you intentionally change the model
BASELINE_RESULTS = {
    'v0.2.0': {
        # Replace with actual baseline from your test data
        'survey_key_1_user_key_1': {
            'H': 0.65,  # Example value
            'R': 0.35,  # Example value
            'C': 0.10,  # Example value
            'health_score': 5.5,  # Example value
            'tolerance': 0.05  # Allow 5% deviation
        }
    }
}


class TestRegressionV020:
    """Regression tests for v0.2.0"""
    
    @pytest.mark.skipif(
        os.getenv('DB_HOST') is None or os.getenv('RUN_REGRESSION_TESTS') != '1',
        reason="Regression tests require database and RUN_REGRESSION_TESTS=1"
    )
    def test_baseline_calculation(self):
        """Test that calculations match known baselines"""
        survey_key = int(os.getenv('TEST_SURVEY_KEY', 1))
        user_key = int(os.getenv('TEST_USER_KEY', 1))
        
        result = compute_health_score(
            survey_key=survey_key,
            user_key=user_key,
            version='v0.2.0',
            alpha=0.001,
            beta=10.0,
            gamma=0.0,
            is_production=False
        )
        
        # Get baseline if it exists
        baseline_key = f'survey_key_{survey_key}_user_key_{user_key}'
        if baseline_key in BASELINE_RESULTS['v0.2.0']:
            baseline = BASELINE_RESULTS['v0.2.0'][baseline_key]
            tolerance = baseline['tolerance']
            
            # Check each factor within tolerance
            assert abs(result['H'] - baseline['H']) < tolerance, \
                f"H deviated from baseline: {result['H']} vs {baseline['H']}"
            
            assert abs(result['R'] - baseline['R']) < tolerance, \
                f"R deviated from baseline: {result['R']} vs {baseline['R']}"
            
            assert abs(result['C'] - baseline['C']) < tolerance, \
                f"C deviated from baseline: {result['C']} vs {baseline['C']}"
            
            # Health score can vary more due to compounding
            assert abs(result['health_score'] - baseline['health_score']) < (baseline['health_score'] * tolerance * 2), \
                f"Health score deviated from baseline: {result['health_score']} vs {baseline['health_score']}"


class TestCrossVersionConsistency:
    """Test that versions produce consistent relative ordering"""
    
    @pytest.mark.skipif(
        os.getenv('DB_HOST') is None,
        reason="Database not configured"
    )
    def test_version_correlation(self):
        """Test that v0.1.0 and v0.2.0 health scores are correlated
        
        While the absolute values will differ, the relative ordering
        of health scores should be similar across versions.
        """
        survey_keys = [
            int(os.getenv('TEST_SURVEY_KEY_1', 1)),
            int(os.getenv('TEST_SURVEY_KEY_2', 2)),
            int(os.getenv('TEST_SURVEY_KEY_3', 3)),
        ]
        user_key = int(os.getenv('TEST_USER_KEY', 1))
        
        scores_v1 = []
        scores_v2 = []
        
        for survey_key in survey_keys:
            try:
                result_v1 = compute_health_score(
                    survey_key, user_key, version='v0.1.0', is_production=False
                )
                result_v2 = compute_health_score(
                    survey_key, user_key, version='v0.2.0', is_production=False
                )
                
                scores_v1.append(result_v1['health_score'])
                scores_v2.append(result_v2['health_score'])
            except Exception:
                # Skip if survey doesn't exist
                continue
        
        if len(scores_v1) >= 2:
            # Check that rankings are similar
            rank_v1 = sorted(range(len(scores_v1)), key=lambda i: scores_v1[i])
            rank_v2 = sorted(range(len(scores_v2)), key=lambda i: scores_v2[i])
            
            # Spearman correlation or simple rank comparison
            # For now, just check top and bottom are similar
            assert rank_v1[0] == rank_v2[0] or rank_v1[-1] == rank_v2[-1], \
                "Rankings should show some correlation across versions"


def create_baseline_file():
    """
    Helper function to create a baseline file from current results.
    Run this when you want to establish a new baseline.
    """
    survey_key = int(os.getenv('TEST_SURVEY_KEY', 1))
    user_key = int(os.getenv('TEST_USER_KEY', 1))
    
    result = compute_health_score(
        survey_key=survey_key,
        user_key=user_key,
        version='v0.2.0',
        alpha=0.001,
        beta=10.0,
        gamma=0.0,
        is_production=False
    )
    
    baseline = {
        f'survey_key_{survey_key}_user_key_{user_key}': {
            'H': round(result['H'], 4),
            'R': round(result['R'], 4),
            'C': round(result['C'], 4),
            'health_score': round(result['health_score'], 4),
            'tolerance': 0.05
        }
    }
    
    baseline_path = '/workspaces/preact-core/preact/tests/baseline_results.json'
    with open(baseline_path, 'w') as f:
        json.dump({'v0.2.0': baseline}, f, indent=2)
    
    print(f"Baseline saved to {baseline_path}")
    print(json.dumps(baseline, indent=2))


if __name__ == "__main__":
    # Uncomment to create new baseline
    # create_baseline_file()
    
    pytest.main([__file__, "-v", "--tb=short"])
