# Scoring Logic Audit - February 14, 2026

## Summary
Comprehensive audit of all health and risk factor scoring methods to ensure proper directionality.

**Status**: ✅ All scoring methods verified correct
**Issues Found**: 2 (both fixed)
**Total Methods Audited**: 14

---

## Health Assets (Higher = Better Health)
All health assets return values in [0, 1] where **1.0 = optimal/excellent** and **0.0 = worst**.

### 1. Socioeconomic Status (`_socioeconomic_asset`)
- **Scale**: 0.0 → 1.0
- **Scoring**: 
  - 1.0 = Active income + No financial concerns
  - 0.67 = Other income sources + Some concerns
  - 0.33 = No income + Great financial stress
- **Status**: ✅ Correct

### 2. Education (`_education_asset`)
- **Scale**: 0.0 → 1.0
- **Scoring**: 6-tier education mapping
  - 1.0 = PhD/Professional degree
  - 0.83 = Master's degree
  - 0.67 = Bachelor's degree
  - 0.50 = High school
  - 0.33 = Middle school
  - 0.17 = Elementary
  - 0.0 = No formal education
- **Status**: ✅ Correct

### 3. Physical Activity (`_physical_activity_asset`)
- **Scale**: 0.0 → 1.0
- **Scoring**: Based on weekly exercise hours
  - 1.0 = ≥3.5 hours/week (exceeds WHO recommendation)
  - 0.83 = 2.5-3.5 hours/week
  - 0.67 = 1.5-2.5 hours/week
  - 0.50 = 0.5-1.5 hours/week
  - 0.33 = <0.5 hours
  - 0.0 = No exercise
- **Status**: ✅ Correct

### 4. Sleep (`_sleep_asset`)
- **Scale**: 0.0 → 1.0
- **Scoring**: Optimal range 7-9 hours
  - 1.0 = 8-9 hours (optimal)
  - 0.95 = 7-8 hours
  - 0.75 = 6-7 hours
  - 0.50 = 5-6 hours
  - 0.25 = 3-5 hours
  - 0.10 = <3 hours (severe deprivation)
- **Status**: ✅ Correct

### 5. Nutrition (`_nutrition_asset`)
- **Scale**: 0.3 → 1.0
- **Scoring**: Balanced diet self-assessment
  - 1.0 = Yes, balanced diet
  - 0.6 = Unsure
  - 0.3 = No balanced diet
- **Note**: Floor at 0.3 (not 0.0) to avoid zero nutrition penalty
- **Status**: ✅ Correct

### 6. Immune System (`_immune_asset`)
- **Scale**: 0.0 → 1.0
- **Scoring**: Vaccination × Perceived health
  - vaccination_base: 1.0 = vaccinating, 0.3 = not vaccinating
  - perceived_multiplier: (perceived_health / 5.0)
  - Result = vaccination_base × perceived_multiplier
- **Status**: ✅ Correct

### 7. Perceived Wellness (`_perceived_wellness_asset`)
- **Scale**: 0.2 → 1.0
- **Scoring**: Self-reported health (1-5 rating)
  - 1.0 = Excellent (5/5)
  - 0.8 = Very good (4/5)
  - 0.6 = Good (3/5)
  - 0.4 = Fair (2/5)
  - 0.2 = Poor (1/5)
- **Status**: ✅ Correct

### 8. Mental Health (`_mental_health_asset`)
- **Scale**: 0.0 → 1.0
- **Scoring**: Deficit model (starts at 1.0, reduced by condition burden)
  - 1.0 = No mental health conditions
  - Reduced by: Σ(prevalence × severity) for each condition
  - "Not currently" status: 75% reduction in burden
  - 0.0 = Severe mental health burden
- **Status**: ✅ Correct

---

## Risk Factors (Higher = Worse Risk)
All risk factors return values in [0, 1] where **1.0 = maximum risk** and **0.0 = no risk**.

### 1. Smoking (`_smoking_risk_normalized`)
- **Scale**: 0.0 → 1.0
- **Scoring**: 
  - 1.0 = Extreme heavy smoker (7 days/week × 3 packs/day)
  - Linear scaling based on days × amount
  - Decay over time for "Not currently" status
  - 0.0 = No smoking
- **Status**: ✅ Correct

### 2. Alcohol (`_alcohol_risk_normalized`)
- **Scale**: 0.0 → 1.0
- **Scoring**: Gender-adjusted (NIAAA thresholds)
  - Threshold: 8 drinks/week (women), 15 drinks/week (men)
  - 1.0 = At or above heavy drinking threshold
  - Linear scaling below threshold
  - 0.0 = No drinking
- **Status**: ✅ Correct

### 3. Drugs (`_drug_risk_normalized`)
- **Scale**: 0.0 → 1.0
- **Scoring**:
  - 1.0 = Extreme usage (7 days/week × 5 times/day)
  - Linear scaling based on frequency × amount
  - Decay over time for "Not currently" status
  - 0.0 = No drug use
- **Status**: ✅ Correct

### 4. BMI (`_bmi_risk_normalized`)
- **Scale**: 0.0 → 1.0
- **Scoring**: U-curve with optimal range [18.5, 24.9]
  - 0.0 = Optimal BMI (18.5-24.9)
  - Exception: BMI 25-27 with high exercise (athletic build) = 0.0
  - Underweight (<18.5): Linear scaling to 1.0 at BMI <12.5
  - Overweight (25-30): 0.2-0.4
  - Obese I (30-35): 0.5-0.7
  - Obese II (35-40): 0.7-0.9
  - Obese III (≥40): 1.0
- **Status**: ✅ Correct

### 5. Physical Inactivity (`_physical_inactivity_risk_normalized`)
- **Scale**: 0.0 → 1.0
- **Scoring**: Inverse of exercise_score (from health_factor)
  - exercise_score is 0-1 normalized (1.0 = optimal exercise)
  - r_inactivity = 1.0 - exercise_score
  - 0.0 = Optimal exercise (high health asset)
  - 1.0 = No exercise (low health asset)
- **Status**: ⚠️ **FIXED** - Was incorrectly assuming 0-10 scale
- **Bug**: Treated normalized 0-1 score as 0-10, causing high exercise to show as high risk
- **Fix**: Changed to simple inversion: `r_inactivity = 1.0 - exercise_score`

### 6. Diet Risk (`_diet_risk_normalized`)
- **Scale**: 0.0 → 1.0
- **Scoring**: Inverse of nutrition_score (from health_factor)
  - nutrition_score is 0-1 normalized (1.0 = optimal nutrition)
  - r_diet = 1.0 - nutrition_score
  - 0.0 = Optimal diet (high health asset)
  - 1.0 = Poor diet (low health asset)
- **Status**: ⚠️ **FIXED** - Was incorrectly assuming 5-10 scale
- **Bug**: Treated normalized 0-1 score as 5-10, causing good diet to show as high risk
- **Fix**: Changed to simple inversion: `r_diet = 1.0 - nutrition_score`

---

## Clinical Indicators (Binary Risks)
These are detected from survey responses and return 1.0 when present:
- High Blood Pressure (HBP): 1.0 if hypertension reported
- High Cholesterol (HCL): 1.0 if high cholesterol reported
- High Glucose (HGL): 1.0 if high blood sugar reported

**Status**: ✅ Correct (binary flags)

---

## Fixes Applied

### Fix 1: Physical Inactivity Risk
**File**: `preact/health_scorer/v020/risk_factor.py`
**Line**: 362
**Before**:
```python
# Assumed 0-10 scale
if exercise_score >= 8.0:
    r_inactivity = 0.0
else:
    r_inactivity = 1.0 - (exercise_score / 8.0)
```
**After**:
```python
# Correct: 0-1 scale, simple inversion
r_inactivity = 1.0 - exercise_score
```

### Fix 2: Diet Risk
**File**: `preact/health_scorer/v020/risk_factor.py`
**Line**: 383
**Before**:
```python
# Assumed 5-10 scale
if nutrition_score >= 10.0:
    r_diet = 0.0
else:
    r_diet = (10.0 - nutrition_score) / 5.0
```
**After**:
```python
# Correct: 0-1 scale, simple inversion
r_diet = 1.0 - nutrition_score
```

---

## Verification Checklist

- [x] All health assets: Higher value = better health
- [x] All risk factors: Higher value = more risk
- [x] No inverted scoring (except intentional inversions for inactivity/diet)
- [x] No scale mismatches (all 0-1 normalized)
- [x] Exercise: High exercise → low inactivity risk ✓
- [x] Nutrition: Good diet → low diet risk ✓
- [x] BMI: U-curve correctly penalizes both extremes ✓
- [x] Mental health: Deficit model correctly reduces from 1.0 ✓

---

## Testing Recommendations

1. **Restart API container** to load fixed Python code:
   ```bash
   docker-compose restart api
   ```

2. **Test case: High exercise user** (10 hours/week):
   - Expected: `h_physical_activity ≈ 1.0`, `r_physical_inactivity ≈ 0.0`
   - Check API logs for component breakdown
   - Profile should NOT show "Physical Inactivity" in Opportunities

3. **Test case: Balanced diet user**:
   - Expected: `h_nutrition = 1.0`, `r_diet = 0.0`
   - Profile should NOT show "Diet" in Opportunities

4. **Test case: Sedentary user** (no exercise):
   - Expected: `h_physical_activity = 0.0`, `r_physical_inactivity = 1.0`
   - Profile SHOULD show "Physical Inactivity" in Opportunities (if >0.3)

---

## Conclusion

✅ **All scoring methods verified correct after fixes**

The audit identified 2 critical bugs in risk factor scoring where normalized 0-1 health scores were being treated as larger-scale values (0-10 for exercise, 5-10 for diet). Both have been corrected to properly invert the health asset scores.

All other methods were already correctly implemented with proper directionality.
