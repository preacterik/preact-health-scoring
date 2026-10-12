# Health Scorer Test Suite

Comprehensive tests for the PreACT health scoring system.

## Test Files

### Unit Tests (`test_health_scorer_unit.py`)
Tests individual components in isolation:
- **HealthFactorScorer**: Tests H ∈ [0, 1] bounds, component calculations
- **RiskFactorScorer**: Tests R ∈ [0, 1] bounds, risk aggregation
- **ComorbidityFactorScorer**: Tests C ∈ [0, 1] bounds, Charlson Index

**Run**: `pytest test_health_scorer_unit.py -v`

**No database required** - uses mock data

### Integration Tests (`test_health_scorer_integration.py`)
Tests full scoring pipeline end-to-end:
- Version routing (v0.1.0, v0.2.0)
- Database operations
- Model mathematical properties
- Parameter sensitivity
- Error handling

**Run**: `pytest test_health_scorer_integration.py -v`

**Requires database** - set environment variables

### Regression Tests (`test_health_scorer_regression.py`)
Ensures changes don't break existing functionality:
- Baseline comparisons
- Cross-version consistency
- Historical result validation

**Run**: `pytest test_health_scorer_regression.py -v`

**Requires database + baseline file**

### Version Testing (`consumer_version_testing.qmd`)
Quarto document for comparing versions interactively.

## Setup

### 1. Install Dependencies
```bash
pip install pytest pytest-cov python-dotenv
```

### 2. Configure Environment
Create `.env` file:
```bash
# Database
DB_HOST=your-host.com
DB_PORT=5432
DB_NAME=your_database
DB_USER=your_username
DB_PASSWORD=your_password

# Test data
TEST_SURVEY_KEY=123
TEST_USER_KEY=456

# Additional test surveys for regression
TEST_SURVEY_KEY_1=123
TEST_SURVEY_KEY_2=124
TEST_SURVEY_KEY_3=125

# Optional
RUN_REGRESSION_TESTS=1  # Enable regression tests
```

### 3. Run Tests

**All tests:**
```bash
cd /workspaces/preact-core
pytest preact/tests/ -v
```

**Unit tests only (fast, no DB):**
```bash
pytest preact/tests/test_health_scorer_unit.py -v
```

**Integration tests (requires DB):**
```bash
pytest preact/tests/test_health_scorer_integration.py -v
```

**With coverage:**
```bash
pytest preact/tests/ --cov=preact.health_scorer --cov-report=html
```

**Skip slow tests:**
```bash
pytest preact/tests/ -m "not slow"
```

**Run specific test:**
```bash
pytest preact/tests/test_health_scorer_unit.py::TestHealthFactorScorer::test_health_factor_bounded -v
```

## Test Markers

Tests are auto-marked based on file names:
- `@pytest.mark.unit` - Unit tests (no external deps)
- `@pytest.mark.integration` - Integration tests (requires DB)
- `@pytest.mark.slow` - Slow-running tests

**Run only unit tests:**
```bash
pytest -m unit
```

**Run only integration tests:**
```bash
pytest -m integration
```

## Creating Regression Baselines

When you want to establish new baseline results:

```python
from preact.tests.test_health_scorer_regression import create_baseline_file
create_baseline_file()
```

This creates `baseline_results.json` with current outputs.

## CI/CD Integration

Add to your CI pipeline (GitHub Actions, GitLab CI, etc.):

```yaml
# .github/workflows/test.yml
name: Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    
    steps:
      - uses: actions/checkout@v2
      
      - name: Set up Python
        uses: actions/setup-python@v2
        with:
          python-version: '3.9'
      
      - name: Install dependencies
        run: |
          pip install pytest pytest-cov
          pip install -r requirements.txt
      
      - name: Run unit tests
        run: pytest preact/tests/test_health_scorer_unit.py -v
      
      - name: Run integration tests
        env:
          DB_HOST: ${{ secrets.DB_HOST }}
          DB_NAME: ${{ secrets.DB_NAME }}
          DB_USER: ${{ secrets.DB_USER }}
          DB_PASSWORD: ${{ secrets.DB_PASSWORD }}
          TEST_SURVEY_KEY: ${{ secrets.TEST_SURVEY_KEY }}
          TEST_USER_KEY: ${{ secrets.TEST_USER_KEY }}
        run: pytest preact/tests/test_health_scorer_integration.py -v
```

## Best Practices

1. **Run unit tests frequently** - Fast feedback during development
2. **Run integration tests before commits** - Catch DB issues
3. **Update baselines when model changes** - Keep regression tests relevant
4. **Add tests for new features** - Maintain coverage
5. **Use descriptive test names** - Document expected behavior

## Troubleshooting

**"Database not configured" errors:**
- Set `DB_HOST` and related environment variables
- Check database connectivity

**"Survey not found" errors:**
- Verify `TEST_SURVEY_KEY` and `TEST_USER_KEY` exist in your database
- Check survey.fact_survey table

**Import errors:**
- Verify Python path includes `/workspaces/preact-core`
- Check that folder names match (v010, v020 not v0.1.0, v0.2.0)

**Assertion failures:**
- Check if model was intentionally changed
- Update baseline values if needed
- Verify test data hasn't been modified in database
