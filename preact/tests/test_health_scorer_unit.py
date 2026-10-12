"""
Unit Tests for Health Scorer v0.2.0 Components

Tests individual factor scorers (health, risk, comorbidity) to ensure
each component works correctly in isolation.
"""

import pytest
import sys
sys.path.insert(0, '/workspaces/preact-core')

from preact.health_scorer.v020.health_factor import HealthFactorScorer
from preact.health_scorer.v020.risk_factor import RiskFactorScorer
from preact.health_scorer.v020.comorbidity_factor import ComorbidityFactorScorer


# Scorers read answers keyed by numeric question_key, looked up from the real
# survey question_ids (see preact.health_scorer.utils.build_survey_data).
HEALTH_QUESTIONS = [
    'income', 'finance', 'education', 'exercise', 'exercisedayperweek',
    'exerciseamount', 'sleepamount', 'balanceddiet', 'vaccinations',
    'allergies', 'perceivedhealth', 'mentalhealth',
]
RISK_QUESTIONS = [
    'smoke', 'smokedayperweek', 'smokeamount', 'alcohol', 'alcoholdayperweek',
    'alcoholamount', 'recdrugs', 'drugfrequency', 'drugamount',
    'weightvalue', 'weightunit', 'heightvalue', 'heightunit',
]


def question_map_for(question_ids):
    return {qid: key for key, qid in enumerate(question_ids, start=1)}


def keyed(question_map, answers):
    """{question_id: answer} -> {question_key: answer}"""
    return {question_map[qid]: value for qid, value in answers.items()}


class TestHealthFactorScorer:
    """Test HealthFactorScorer component"""
    
    question_map = question_map_for(HEALTH_QUESTIONS)

    @pytest.fixture
    def scorer(self):
        return HealthFactorScorer(self.question_map, {}, {})
    
    def test_health_factor_bounded(self, scorer):
        """Test that H is always in [0, 1]"""
        survey_data = {
            'health': {},
            'age_days': 10950  # 30 years
        }
        
        H, _, _, _, _ = scorer.score(survey_data)
        
        assert 0 <= H <= 1, f"H = {H} is outside valid range [0, 1]"
    
    def test_health_factor_perfect_inputs(self, scorer):
        """Test H with optimal health inputs"""
        survey_data = {
            'health': keyed(self.question_map, {
                'income': 'Active income',
                'finance': 'I do not have any concerns',
                'education': 'PhD',
                'exercise': 'Yes',
                'exercisedayperweek': '5',
                'exerciseamount': '1',
                'sleepamount': '8',
                'balanceddiet': 'Yes',
                'vaccinations': 'Yes',
                'allergies': 'No',
                'perceivedhealth': '5',
                'mentalhealth': 'No',
            }),
            'age_days': 10950
        }
        
        H, _, _, _, _ = scorer.score(survey_data)
        
        # Perfect inputs should give high H (but may not be exactly 1.0)
        assert H > 0.7, f"Expected H > 0.7 for optimal inputs, got {H}"
    
    def test_health_factor_poor_inputs(self, scorer):
        """Test H with poor health inputs"""
        survey_data = {
            'health': keyed(self.question_map, {
                'income': 'No income',
                'finance': 'Very concerned',
                'education': 'None',
                'exercise': 'No',
                'sleepamount': '4',
                'balanceddiet': 'No',
                'vaccinations': 'No',
                'allergies': 'Yes',
                'perceivedhealth': '1',
            }),
            'age_days': 10950
        }
        
        H, _, _, _, _ = scorer.score(survey_data)
        
        # Poor inputs should give low H
        assert H < 0.5, f"Expected H < 0.5 for poor inputs, got {H}"
    
    def test_health_factor_missing_data(self, scorer):
        """Test H handles missing data gracefully"""
        survey_data = {
            'health': {},
            'age_days': 10950
        }
        
        # Should not raise error
        H, _, _, _, _ = scorer.score(survey_data)
        
        assert 0 <= H <= 1, "H should be valid even with missing data"


class TestRiskFactorScorer:
    """Test RiskFactorScorer component"""
    
    question_map = question_map_for(RISK_QUESTIONS)

    @pytest.fixture
    def scorer(self):
        return RiskFactorScorer(self.question_map, {}, {}, {})
    
    def test_risk_factor_bounded(self, scorer):
        """Test that R is always in [0, 1]"""
        survey_data = {
            'age_days': 10950,
            'sex_country': {'sex': 'Male'}
        }
        
        R, _ = scorer.score(survey_data, exercise_score=0.5, nutrition_score=0.5, exercise_data={})
        
        assert 0 <= R <= 1, f"R = {R} is outside valid range [0, 1]"
    
    def test_risk_factor_no_risks(self, scorer):
        """Test R with no risk factors"""
        survey_data = {
            'age_days': 10950,
            'sex_country': {'sex': 'Male'},
            'risk': keyed(self.question_map, {
                'smoke': 'No',
                'alcohol': 'No',
                'recdrugs': 'No',
            })
        }
        
        R, _ = scorer.score(survey_data, exercise_score=1.0, nutrition_score=1.0, exercise_data={'days': 7, 'hours': 10})
        
        # No risks should give low R
        assert R < 0.3, f"Expected R < 0.3 with no risks, got {R}"
    
    def test_risk_factor_high_risks(self, scorer):
        """Test R with multiple risk factors"""
        survey_data = {
            'age_days': 10950,
            'sex_country': {'sex': 'Male'},
            'risk': keyed(self.question_map, {
                'smoke': 'Yes', 'smokedayperweek': '7', 'smokeamount': '2',
                'alcohol': 'Yes', 'alcoholdayperweek': '7', 'alcoholamount': '4',
                'recdrugs': 'Yes', 'drugfrequency': '5', 'drugamount': '2',
                'weightvalue': '250', 'weightunit': 'lbs',
                'heightvalue': '66', 'heightunit': 'inches',
            })
        }
        
        R, _ = scorer.score(survey_data, exercise_score=0.0, nutrition_score=0.0, exercise_data={})
        
        # Multiple risks should give high R
        assert R > 0.4, f"Expected R > 0.4 with multiple risks, got {R}"


class TestComorbidityFactorScorer:
    """Test ComorbidityFactorScorer component"""
    
    @pytest.fixture
    def scorer(self):
        question_map = {
            'comorbidity': 1,
            'familyhx': 2
        }
        # Key 1 is the "None" condition sentinel, so real conditions start at 2
        condition_weights = {
            2: 1,  # Basic condition
            3: 2,  # More severe
            4: 6   # Very severe
        }
        condition_name_to_key = {
            'diabetes': 2,
            'heart disease': 3,
            'cancer': 4
        }
        return ComorbidityFactorScorer(question_map, {}, condition_weights, condition_name_to_key, {}, {})

    def test_comorbidity_factor_bounded(self, scorer):
        """Test that C is always in [0, 1]"""
        survey_data = {
            'comorbidity': {1: []},
            'age_days': 10950
        }
        
        C, _ = scorer.score(survey_data)
        
        assert 0 <= C <= 1, f"C = {C} is outside valid range [0, 1]"
    
    def test_comorbidity_factor_no_conditions(self, scorer):
        """Test C with no conditions"""
        survey_data = {
            'comorbidity': {1: []},
            'age_days': 10950
        }
        
        C, _ = scorer.score(survey_data)
        
        # No conditions should give C = 0
        assert C == 0.0, f"Expected C = 0 with no conditions, got {C}"
    
    def test_comorbidity_factor_single_condition(self, scorer):
        """Test C with one condition"""
        survey_data = {
            'comorbidity': {1: [2]},  # Diabetes (weight = 1)
            'age_days': 10950
        }
        
        C, _ = scorer.score(survey_data)
        
        # Single mild condition should give C in reasonable range
        assert 0 < C < 0.3, f"Expected 0 < C < 0.3 for single mild condition, got {C}"
    
    def test_comorbidity_factor_multiple_conditions(self, scorer):
        """Test C with multiple severe conditions"""
        survey_data = {
            'comorbidity': {1: [2, 3, 4]},  # Diabetes, heart disease, cancer
            'age_days': 10950
        }
        
        C, _ = scorer.score(survey_data)
        
        # Multiple conditions including severe should give higher C
        assert C > 0.5, f"Expected C > 0.5 for multiple severe conditions, got {C}"


class TestAnswersReachScorers:
    """
    Stored answers go through utils.build_survey_data, which coerces each by its
    question's data type. Several "integer" questions offer fractions and labelled
    scale ends; those used to be dropped (2026-10-12 review, S1).
    """

    # question_id -> (question_key, data type, role) as in survey.dim_survey_questions
    QUESTIONS = {
        'exercise': (36, 'varchar', 'is_health_factor'),
        'exercisedayperweek': (37, 'integer', 'is_health_factor'),
        'exerciseamount': (38, 'integer', 'is_health_factor'),
        'sleepamount': (39, 'integer', 'is_health_factor'),
        'smoke': (18, 'varchar', 'is_risk_factor'),
        'smokedayperweek': (19, 'integer', 'is_risk_factor'),
        'smokeamount': (20, 'integer', 'is_risk_factor'),
        'alcohol': (14, 'varchar', 'is_risk_factor'),
        'alcoholdayperweek': (15, 'integer', 'is_risk_factor'),
        'alcoholamount': (16, 'integer', 'is_risk_factor'),
        'recdrugs': (26, 'varchar', 'is_risk_factor'),
        'drugfrequency': (28, 'integer', 'is_risk_factor'),
    }
    question_map = {qid: key for qid, (key, _, _) in QUESTIONS.items()}

    def survey(self, answers):
        from preact.health_scorer.utils import build_survey_data
        rows = []
        for qid, response in answers.items():
            key, data_type, role = self.QUESTIONS[qid]
            rows.append({'question_key': key, 'response': response,
                         'response_data_type': data_type, role: True})
        survey_data = build_survey_data(rows, 10950)
        survey_data['sex_country'] = {'sex': 'Male'}
        return survey_data

    @pytest.mark.parametrize("raw,expected", [
        ("3", 3),
        ("0.25", 0.25),
        ("More than 5 drinks per day", "More than 5 drinks per day"),
        ("Less than 15 minutes", "Less than 15 minutes"),
        ("", None),
    ])
    def test_integer_answers_kept(self, raw, expected):
        from preact.health_scorer.utils import _coerce_value
        assert _coerce_value(raw, "integer") == expected

    @pytest.mark.parametrize("days,amount,expected", [
        ("5", "More than 2 hours per day", 1.0),   # 12.5 h a week
        ("5", "0.5", 0.83),                        # 2.5 h
        ("1", "Less than 15 minutes", 0.33),       # 0.25 h
        ("3", "0.25", 0.50),                       # 0.75 h
    ])
    def test_exercise_amounts(self, days, amount, expected):
        scorer = HealthFactorScorer(self.question_map, {}, {})
        survey_data = self.survey({'exercise': 'Yes', 'exercisedayperweek': days,
                                   'exerciseamount': amount})
        _, a3, _, _, _ = scorer.score(survey_data)
        assert a3 == pytest.approx(expected)

    @pytest.mark.parametrize("answer,expected", [
        ("Less than 3 hours", 0.10),
        ("More than 9 hours per day", 0.10),   # long sleep scored low on purpose (Erik, 2026-10-12)
        ("8", 1.0),
    ])
    def test_sleep_amounts(self, answer, expected):
        scorer = HealthFactorScorer(self.question_map, {}, {})
        _, _, _, _, components = scorer.score(self.survey({'sleepamount': answer}))
        assert components['sleep'] == pytest.approx(expected)

    def test_heaviest_use_scores_full_risk(self):
        scorer = RiskFactorScorer(self.question_map, {}, {}, {})
        survey_data = self.survey({
            'smoke': 'Yes', 'smokedayperweek': '7',
            'smokeamount': 'More than 5 packs/cartridges per day',
            'alcohol': 'Yes', 'alcoholdayperweek': '7',
            'alcoholamount': 'More than 5 drinks per day',
            'recdrugs': 'Yes', 'drugfrequency': 'More than 5 uses per week',
        })
        _, components = scorer.score(survey_data, exercise_score=1.0, nutrition_score=1.0)
        assert components['smoking'] == 1.0
        assert components['alcohol'] == 1.0
        assert components['drugs'] == pytest.approx(6 / 35)


class TestMentalHealthBySex:
    """The lookup lists Female before Male; "male" is inside "female" (S2)."""

    question_map = {'mentalhealth': 1, 'mentalhealthcondition': 2}
    lookup = {41: [
        {'condition_name': 'Anxiety/Panic Attacks', 'gender': 'Female', 'prevalence': 0.06, 'severity': 4.0},
        {'condition_name': 'Anxiety/Panic Attacks', 'gender': 'Male', 'prevalence': 0.01, 'severity': 4.0},
    ]}

    @pytest.mark.parametrize("sex,burden", [
        ("Male", 0.04), ("Female", 0.24), ("Intersex", 0.14), (None, 0.14),
    ])
    def test_figures_for_sex(self, sex, burden):
        scorer = HealthFactorScorer(self.question_map, {}, self.lookup)
        survey_data = {'health': {1: 'Yes', 2: [41]}, 'sex_country': {'sex': sex}}
        _, _, _, _, components = scorer.score(survey_data)
        assert components['mental_health'] == pytest.approx(1.0 - burden)


def test_clinical_indicator_tracking_names():
    """High cholesterol and glucose are HTC and HPG; tracking used HCL and HGL (S4)."""
    scorer = RiskFactorScorer({}, {}, {}, {})
    survey_data = {'age_days': 10950,
                   'indicators': {'high_cholesterol': True, 'high_glucose': True}}
    _, components = scorer.score(survey_data)
    assert components['high_cholesterol'] == 1.0
    assert components['high_glucose'] == 1.0


def test_all_factors_independent():
    """Test that factor scorers can be instantiated independently"""
    question_map = {'test': 1}
    
    health_scorer = HealthFactorScorer(question_map, {}, {})
    risk_scorer = RiskFactorScorer(question_map, {}, {}, {})
    comorbidity_scorer = ComorbidityFactorScorer(question_map, {}, {}, {}, {}, {})
    
    assert health_scorer is not None
    assert risk_scorer is not None
    assert comorbidity_scorer is not None


@pytest.mark.parametrize("version,scorer_name", [
    ("v0.1.0", "compute_overall_health_score"),
    ("v0.2.0", "compute_v020"),
])
@pytest.mark.parametrize("is_production", [True, False])
def test_router_passes_is_production(monkeypatch, version, scorer_name, is_production):
    """Test-mode runs (is_production=False) must reach the scorer as such"""
    from preact.health_scorer import health_scorer_router as router
    seen = {}
    monkeypatch.setattr(router, scorer_name, lambda *args, **kwargs: seen.update(kwargs) or {})
    monkeypatch.setattr(router, "get_model_version_id", lambda version: 1)
    monkeypatch.setattr(router, "get_parameter_defaults", lambda version: None)

    router.compute_health_score(1, 2, version=version, is_production=is_production)

    assert seen["is_production"] is is_production


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
