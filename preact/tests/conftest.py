"""
Pytest configuration and fixtures for health scorer tests

Provides shared fixtures and configuration for all test files.
"""

import pytest
import os
import sys
sys.path.insert(0, '/workspaces/preact-core')


@pytest.fixture(scope="session")
def db_config():
    """Database configuration from environment variables"""
    return {
        'host': os.getenv('DB_HOST'),
        'port': os.getenv('DB_PORT', '5432'),
        'database': os.getenv('DB_NAME'),
        'user': os.getenv('DB_USER'),
        'password': os.getenv('DB_PASSWORD'),
    }


@pytest.fixture(scope="session")
def test_survey_data():
    """Test survey and user keys from environment"""
    return {
        'survey_key': int(os.getenv('TEST_SURVEY_KEY', 1)),
        'user_key': int(os.getenv('TEST_USER_KEY', 1)),
    }


@pytest.fixture
def sample_survey_data():
    """Sample survey data for unit tests (no DB required)"""
    return {
        'demographics': {
            'age_days': 10950,  # 30 years
            'sex': 'Male'
        },
        'health': {
            'income': 'Medium',
            'education': 'College',
            'exercise_freq': 3,
            'exercise_duration': 30,
            'sleep_hours': 7,
            'sleep_quality': 'Good',
            'vaccination': 'Yes',
            'perceived_health': 'Good'
        },
        'risk': {
            'smoking': 'Never',
            'alcohol_freq': 'Occasionally',
            'drug_use': 'Never',
            'weight': 180,
            'weight_unit': 'lbs',
            'height': 70,
            'height_unit': 'inches'
        },
        'comorbidity': {
            'conditions': []
        }
    }


def pytest_configure(config):
    """Configure pytest markers"""
    config.addinivalue_line(
        "markers", "slow: marks tests as slow (deselect with '-m \"not slow\"')"
    )
    config.addinivalue_line(
        "markers", "integration: marks tests as integration tests requiring DB"
    )
    config.addinivalue_line(
        "markers", "unit: marks tests as unit tests (no external dependencies)"
    )


def pytest_collection_modifyitems(config, items):
    """Auto-mark tests based on naming"""
    for item in items:
        # Auto-mark integration tests
        if "integration" in item.nodeid:
            item.add_marker(pytest.mark.integration)
        # Auto-mark unit tests
        elif "unit" in item.nodeid:
            item.add_marker(pytest.mark.unit)
