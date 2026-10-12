"""
Integration Tests for Health Scorer

Tests the full scoring pipeline end-to-end, including database operations,
version routing, and cross-version consistency.
"""

import pytest
import sys
import os
sys.path.insert(0, '/workspaces/preact-core')

from preact.health_scorer import compute_health_score, list_available_versions


class TestVersionRouting:
    """Test version routing and selection"""
    
    def test_available_versions(self):
        """Test that both versions are registered"""
        versions = list_available_versions()
        
        assert 'v0.1.0' in versions, "v0.1.0 should be available"
        assert 'v0.2.0' in versions, "v0.2.0 should be available"
    
    @pytest.mark.skipif(
        os.getenv('DB_HOST') is None,
        reason="Database not configured (set DB_HOST environment variable)"
    )
    def test_v010_routing(self):
        """Test routing to v0.1.0"""
        # Replace with actual test data
        survey_key = int(os.getenv('TEST_SURVEY_KEY', 1))
        user_key = int(os.getenv('TEST_USER_KEY', 1))
        
        result = compute_health_score(
            survey_key=survey_key,
            user_key=user_key,
            version='v0.1.0',
            is_production=False
        )
        
        assert result['_model_version'] == 'v0.1.0'
        assert 'health_score' in result
        assert 'health_factor' in result
        assert 'risk_factor' in result
        assert 'comorbid_factor' in result
    
    @pytest.mark.skipif(
        os.getenv('DB_HOST') is None,
        reason="Database not configured"
    )
    def test_v020_routing(self):
        """Test routing to v0.2.0"""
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
        
        assert result['_model_version'] == 'v0.2.0'
        assert 'health_score' in result
        assert 'H' in result
        assert 'R' in result
        assert 'C' in result
        assert 0 <= result['H'] <= 1
        assert 0 <= result['R'] <= 1
        assert 0 <= result['C'] <= 1


class TestModelProperties:
    """Test mathematical properties of the model"""
    
    @pytest.mark.skipif(
        os.getenv('DB_HOST') is None,
        reason="Database not configured"
    )
    def test_v020_parabola_properties(self):
        """Test that v0.2.0 produces valid parabolic properties"""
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
        
        # Check coefficients
        a = result['a']
        b = result['b']
        c = result['c']
        
        # a should be negative (parabola opens downward)
        assert a < 0, f"Coefficient a should be negative, got {a}"
        
        # b should be positive (health grows with age initially)
        assert b > 0, f"Coefficient b should be positive, got {b}"
        
        # Check peak age is reasonable
        peak_age = result['peak_age']
        if peak_age != float('inf'):
            assert 0 < peak_age < 150, f"Peak age {peak_age} outside plausible range"
    
    @pytest.mark.skipif(
        os.getenv('DB_HOST') is None,
        reason="Database not configured"
    )
    def test_v020_factor_relationships(self):
        """Test that H, R, C have expected relationships with coefficients"""
        survey_key = int(os.getenv('TEST_SURVEY_KEY', 1))
        user_key = int(os.getenv('TEST_USER_KEY', 1))
        
        alpha, beta, gamma = 0.001, 10.0, 0.0
        
        result = compute_health_score(
            survey_key=survey_key,
            user_key=user_key,
            version='v0.2.0',
            alpha=alpha,
            beta=beta,
            gamma=gamma,
            is_production=False
        )
        
        H, R, C = result['H'], result['R'], result['C']
        a, b, c = result['a'], result['b'], result['c']
        
        # Check relationships: a = -α·R, b = β·H, c = γ·C
        assert abs(a - (-alpha * R)) < 0.0001, "a should equal -α·R"
        assert abs(b - (beta * H)) < 0.0001, "b should equal β·H"
        assert abs(c - (gamma * C)) < 0.0001, "c should equal γ·C"


class TestParameterSensitivity:
    """Test sensitivity to parameter changes"""
    
    @pytest.mark.skipif(
        os.getenv('DB_HOST') is None,
        reason="Database not configured"
    )
    def test_alpha_sensitivity(self):
        """Test that changing alpha affects curvature"""
        survey_key = int(os.getenv('TEST_SURVEY_KEY', 1))
        user_key = int(os.getenv('TEST_USER_KEY', 1))
        
        result_low = compute_health_score(
            survey_key, user_key, version='v0.2.0',
            alpha=0.0001, beta=10.0, gamma=0.0, is_production=False
        )
        
        result_high = compute_health_score(
            survey_key, user_key, version='v0.2.0',
            alpha=0.01, beta=10.0, gamma=0.0, is_production=False
        )
        
        # Higher alpha should give more negative 'a' (steeper downward curve)
        assert result_high['a'] < result_low['a'], "Higher alpha should give more negative a"
    
    @pytest.mark.skipif(
        os.getenv('DB_HOST') is None,
        reason="Database not configured"
    )
    def test_beta_sensitivity(self):
        """Test that changing beta affects linear growth"""
        survey_key = int(os.getenv('TEST_SURVEY_KEY', 1))
        user_key = int(os.getenv('TEST_USER_KEY', 1))
        
        result_low = compute_health_score(
            survey_key, user_key, version='v0.2.0',
            alpha=0.001, beta=5.0, gamma=0.0, is_production=False
        )
        
        result_high = compute_health_score(
            survey_key, user_key, version='v0.2.0',
            alpha=0.001, beta=20.0, gamma=0.0, is_production=False
        )
        
        # Higher beta should give higher 'b' (steeper initial growth)
        assert result_high['b'] > result_low['b'], "Higher beta should give higher b"


class TestErrorHandling:
    """Test error handling and edge cases"""
    
    def test_invalid_version(self):
        """Test that invalid version raises error"""
        with pytest.raises(ValueError, match="not found in database|not registered"):
            compute_health_score(
                survey_key=1,
                user_key=1,
                version='v9.9.9',
                is_production=False
            )
    
    @pytest.mark.skipif(
        os.getenv('DB_HOST') is None,
        reason="Database not configured"
    )
    def test_missing_survey_data(self):
        """Test handling of non-existent survey"""
        # Use obviously fake IDs
        with pytest.raises(Exception):  # Should raise some kind of error
            compute_health_score(
                survey_key=999999999,
                user_key=999999999,
                version='v0.2.0',
                is_production=False
            )


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
