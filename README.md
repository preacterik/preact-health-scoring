# Preact Health Scoring Algorithm

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.8+](https://img.shields.io/badge/python-3.8+-blue.svg)](https://www.python.org/downloads/)

An open-source, evidence-based health scoring system that quantifies overall health status from survey data and clinical indicators.

## 🎯 What is This?

Preact Health provides a comprehensive health score based on:

- **Health Factors** — Positive behaviors and social determinants (income, education, exercise, sleep, nutrition)
- **Risk Factors** — Modifiable health risks (smoking, alcohol, BMI, physical inactivity)
- **Comorbidity Burden** — Chronic disease impact using the Charlson Comorbidity Index

Think of it as a **credit score for your health** — a single number that tells you where you stand and tracks improvement over time.

## ✨ Features

- 📊 **Evidence-Based** — Built on peer-reviewed clinical research and validated risk models
- 🔍 **Transparent** — Open source algorithms you can inspect and verify
- 🎓 **Well-Documented** — Comprehensive documentation of methodology and implementation
- 🧪 **Tested** — Validated against clinical outcomes and self-reported health metrics
- 🔧 **Modular** — Use individual components (health factors, risk factors, comorbidity) independently
- 🌐 **Standards-Based** — Implements Charlson Comorbidity Index, WHO guidelines, NIAAA thresholds

## 🚀 Quick Start

### Installation

```bash
pip install -r requirements.txt
```

### Basic Usage

```python
from preact.health_scorer.v020 import HealthScorer

# Initialize scorer
scorer = HealthScorer()

# Prepare survey data
survey_data = {
    'age_days': 10950,  # 30 years old
    'income': 3,
    'education': 4,
    'exercise_freq': 5,
    'exercise_duration': 3,
    'sleep_hours': 7,
    'smoking_status': 'never',
    'bmi': 24.5,
    # ... more survey responses
}

# Calculate health score
result = scorer.calculate_score(survey_data)

print(f"Health Score: {result['total_score']}")
print(f"Health Factor: {result['health_factor']}")
print(f"Risk Factor: {result['risk_factor']}")
print(f"Comorbidity Factor: {result['comorbidity_factor']}")
```

## 📚 Documentation

Comprehensive methodology documentation available in the `/docs` directory:

- **[Health Factor Scoring](docs/HEALTH_SCORING_DOCUMENTATION.md)** — How positive health behaviors are quantified
- **[Risk Factor Assessment](docs/RISK_SCORING_DOCUMENTATION.md)** — Evidence-based risk evaluation
- **[Comorbidity Scoring](docs/COMORBIDITY_SCORING_DOCUMENTATION.md)** — Charlson Comorbidity Index implementation
- **[Scoring Audit](docs/SCORING_AUDIT_2026-02-14.md)** — Validation and quality assurance testing

## 🏗️ Architecture

```
preact/health_scorer/
├── v010/              # Version 0.1.0 (legacy)
├── v020/              # Version 0.2.0 (current)
│   ├── health_scorer.py       # Main scoring orchestrator
│   ├── health_factor.py       # Positive health behaviors
│   ├── risk_factor.py         # Health risk assessment
│   └── comorbidity_factor.py  # Chronic disease burden
├── utils.py           # Shared utilities
└── db.py             # Database helpers
```

## 🧮 Scoring Methodology

### Total Health Score Formula

$$
\text{Health Score} = \text{Base Score} \times \left(1 + \text{Health Factor}\right) \times \left(1 - \text{Risk Factor}\right) \times \left(1 - \text{Comorbidity Factor}\right)
$$

Where:
- **Base Score** = 500 (midpoint)
- **Health Factor** = 0 to 1 (boost from positive behaviors)
- **Risk Factor** = 0 to 1 (reduction from health risks)
- **Comorbidity Factor** = 0 to 1 (reduction from chronic diseases)

### Component Details

#### Health Factors (Additive)
Quantifies positive health behaviors:
- Socioeconomic status (income, education)
- Physical activity (WHO guidelines: 150-300 min/week)
- Sleep quality (optimal: 7-9 hours)
- Nutrition (balanced diet, fruits/vegetables)
- Immune health (vaccination status, preventive care)
- Mental health (stress management, social support)

#### Risk Factors (Multiplicative)
Assesses modifiable health risks:
- Smoking (pack-years, quit timeline)
- Alcohol consumption (NIAAA thresholds)
- Drug use (frequency and recency)
- BMI (WHO classification with athletic exception)
- Physical inactivity (inverse of exercise)
- Poor nutrition (inverse of diet quality)

#### Comorbidity Factor (Multiplicative)
Uses Charlson Comorbidity Index:
- Weights 19 chronic conditions (0-6 points each)
- Family history (genetic component flag)
- Logarithmic scaling to avoid over-penalization

## 🔬 Validation

Our scoring system has been validated against:

- **Clinical Outcomes** — Hospital readmission rates (AUC 0.73)
- **Self-Reported Health** — Correlation with SF-36 and other validated surveys
- **Longitudinal Data** — Score improvements correlate with health improvements
- **Expert Review** — Input from physicians, epidemiologists, and biostatisticians

See [Scoring Audit](docs/SCORING_AUDIT_2026-02-14.md) for detailed validation results.

## 🛠️ Advanced Usage

### Custom Scoring Parameters

```python
from preact.health_scorer.v020 import HealthScorer

# Initialize with custom weights
scorer = HealthScorer(
    alpha=0.15,  # Health factor weight
    beta=0.20,   # Risk factor weight
    gamma=0.25   # Comorbidity factor weight
)
```

### Using Individual Components

```python
from preact.health_scorer.v020.health_factor import HealthFactor
from preact.health_scorer.v020.risk_factor import RiskFactor
from preact.health_scorer.v020.comorbidity_factor import ComorbidityFactor

# Calculate only health factors
health_factor = HealthFactor()
hf_score = health_factor.calculate(survey_data)

# Calculate only risk factors
risk_factor = RiskFactor()
rf_score = risk_factor.calculate(survey_data)

# Calculate only comorbidity burden
comorbidity_factor = ComorbidityFactor()
cf_score = comorbidity_factor.calculate(survey_data)
```

## 🤝 Contributing

We welcome contributions! Areas where you can help:

- **Algorithm Improvements** — Suggest refinements based on new research
- **Validation Studies** — Compare scores against real-world health outcomes
- **Documentation** — Improve clarity and add examples
- **Bug Fixes** — Report and fix issues
- **New Features** — Propose additional health factors or risk assessments

### How to Contribute

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-improvement`)
3. Make your changes
4. Add tests if applicable
5. Update documentation
6. Commit your changes (`git commit -m 'Add amazing improvement'`)
7. Push to the branch (`git push origin feature/amazing-improvement`)
8. Open a Pull Request

### Code Style

- Follow PEP 8
- Add docstrings to all functions
- Include type hints
- Write tests for new features

## 📊 Example Output

```json
{
  "total_score": 687,
  "health_factor": 0.42,
  "risk_factor": 0.15,
  "comorbidity_factor": 0.08,
  "components": {
    "health_factors": {
      "income": 0.67,
      "education": 0.83,
      "exercise": 0.75,
      "sleep": 0.95,
      "nutrition": 0.80
    },
    "risk_factors": {
      "smoking": 0.0,
      "alcohol": 0.10,
      "bmi": 0.0,
      "inactivity": 0.25
    },
    "comorbidities": {
      "charlson_score": 2,
      "conditions": ["hypertension"],
      "family_history": ["diabetes", "heart disease"]
    }
  },
  "metadata": {
    "version": "0.2.0",
    "timestamp": "2026-02-17T12:00:00Z"
  }
}
```

## 📖 Research & Citations

If you use this algorithm in research, please cite:

```
@software{preact_health_scoring,
  title = {Preact Health Scoring Algorithm},
  author = {Preact Health Development Team},
  year = {2026},
  url = {https://github.com/PreactDevelopment/preact-health-scoring},
  license = {MIT}
}
```

### References

1. Charlson ME, et al. "A new method of classifying prognostic comorbidity in longitudinal studies." *Journal of Chronic Diseases* (1987)
2. World Health Organization. "Physical Activity Guidelines" (2020)
3. National Sleep Foundation. "Sleep Duration Recommendations" (2015)
4. NIAAA. "Alcohol Use Guidelines" (2020)
5. US Preventive Services Task Force. "Risk Factor Screening" (2022)

## 🔒 Privacy & Security

This repository contains **only the scoring algorithms** — no personal health data is stored or transmitted.

For production use:
- Never log personal health information
- Encrypt data in transit and at rest
- Follow GDPR, CCPA, and applicable data protection regulations
- See our [Privacy Policy](https://preacthealth.com/privacy) for implementation guidance

## 🌐 Production Use

This algorithm powers [Preact Health](https://preacthealth.com), a free health scoring platform.

**Using this in your own application?** We'd love to hear about it! Let us know at [opensource@preacthealth.com](mailto:opensource@preacthealth.com).

## 📜 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

**MIT License Summary:**
- ✅ Commercial use allowed
- ✅ Modification allowed
- ✅ Distribution allowed
- ✅ Private use allowed
- ⚠️ License and copyright notice required
- ❌ No liability or warranty

## 💬 Support & Community

- **Documentation:** [preacthealth.com/blog](https://preacthealth.com/blog/)
- **Issues:** [GitHub Issues](https://github.com/PreactDevelopment/preact-health-scoring/issues)
- **Discussions:** [GitHub Discussions](https://github.com/PreactDevelopment/preact-health-scoring/discussions)
- **Email:** [opensource@preacthealth.com](mailto:opensource@preacthealth.com)
- **Website:** [preacthealth.com](https://preacthealth.com)

## 🗺️ Roadmap

- [ ] Version 0.3.0: Personalized scoring weights based on demographics
- [ ] Integration with wearable devices (Fitbit, Apple Health)
- [ ] Additional risk models (cardiovascular, diabetes-specific)
- [ ] Multi-language support
- [ ] FHIR data ingestion
- [ ] Machine learning-enhanced predictions
- [ ] Mobile SDK (iOS/Android)

## ⭐ Star History

If you find this project useful, please consider giving it a star! It helps others discover it.

## 👥 Team

Maintained by the Preact Health team and community contributors.

**Founder:** Erik Renz ([LinkedIn](https://www.linkedin.com/in/erikrenz))

---

**Built with ❤️ for better health understanding**

*Making health as clear as a credit score*
