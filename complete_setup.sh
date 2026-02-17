#!/bin/bash

# Complete setup script for preact-health-scoring repository
# This script will:
# 1. Clean up any duplicated directories
# 2. Remove non-public documentation
# 3. Initialize git and create initial commit
# 4. Provide instructions for creating GitHub repo and pushing

echo "=== Preact Health Scoring - Complete Setup Script ==="
echo ""

# Navigate to repository root
cd /home/codespace/preact-health-scoring || exit 1

# Step 1: Clean up duplicate health_scorer directory in root
echo "Step 1: Cleaning up directory structure..."
if [ -d "health_scorer" ]; then
    echo "  - Removing duplicate health_scorer/ directory from root"
    rm -rf health_scorer/
fi
echo "  ✓ Directory structure cleaned"
echo ""

# Step 2: Remove non-public documentation
echo "Step 2: Removing internal documentation (keeping only public docs)..."
cd docs/ || exit 1

# Keep these public docs:
# - HEALTH_SCORING_DOCUMENTATION.md
# - RISK_SCORING_DOCUMENTATION.md
# - COMORBIDITY_SCORING_DOCUMENTATION.md
# - SCORING_AUDIT_2026-02-14.md

# Remove all internal docs
for file in ARCHITECTURE_REFACTORING.md \
            CLINICAL_REVIEW_PROCESS.md \
            CONSUMERMODEL_USAGE_GUIDE.md \
            DATA_DICTIONARY_AND_TECHNICAL_REFERENCE.md \
            DEPLOYMENT_PACKAGE_README.md \
            FAMILY_HISTORY_SYSTEM.md \
            GIT_TAGS_DEPLOYMENT_GUIDE.md \
            LATENT_FACTORS_GUIDE.md \
            QUICK_START_NEW_ARCHITECTURE.md \
            STAGING_DEPLOYMENT_GUIDE.md \
            UNDERSTANDING_TAGS_VS_BRANCHES.md \
            V0_2_0_PRODUCTION_PARAMETERS.md \
            VERSION_HISTORY.md; do
    if [ -f "$file" ]; then
        echo "  - Removing $file"
        rm "$file"
    fi
done

cd .. || exit 1
echo "  ✓ Internal docs removed, keeping only public scoring documentation"
echo ""

# Step 3: Show final directory structure
echo "Step 3: Final repository structure:"
echo ""
echo "preact-health-scoring/"
echo "├── .git/"
echo "├── .gitignore"
echo "├── LICENSE (MIT)"
echo "├── README.md"
echo "├── requirements.txt"
echo "├── docs/"
echo "│   ├── HEALTH_SCORING_DOCUMENTATION.md"
echo "│   ├── RISK_SCORING_DOCUMENTATION.md"
echo "│   ├── COMORBIDITY_SCORING_DOCUMENTATION.md"
echo "│   └── SCORING_AUDIT_2026-02-14.md"
echo "└── preact/"
echo "    └── health_scorer/"
echo "        ├── __init__.py"
echo "        ├── health_scorer_router.py"
echo "        ├── health_scorer_updated.py"
echo "        ├── health_factor_redesigned.py"
echo "        ├── risk_factor_redesigned.py"
echo "        ├── comorbidity_factor_redesigned.py"
echo "        ├── db.py"
echo "        ├── utils.py"
echo "        ├── v010/ (4 files)"
echo "        └── v020/ (5 files)"
echo ""

# Step 4: Git configuration
echo "Step 4: Configuring git..."
git config user.name "Erik Renz" 2>/dev/null || git config --global user.name "Erik Renz"
git config user.email "erik@preacthealth.com" 2>/dev/null || git config --global user.email "erik@preacthealth.com"
echo "  ✓ Git configured"
echo ""

# Step 5: Add all files
echo "Step 5: Staging all files..."
git add -A
echo "  ✓ Files staged"
echo ""

# Show what will be committed
echo "Files to be committed:"
git status --short | head -20
echo ""

# Step 6: Create initial commit
echo "Step 6: Creating initial commit..."
git commit -m "Initial commit: Preact Health Scoring Algorithm v0.2.0

Open-source health scoring system with comprehensive documentation.

Components:
- Health Factor Scorer (positive behaviors, social determinants)
- Risk Factor Scorer (smoking, alcohol, BMI, etc.)
- Comorbidity Scorer (Charlson Comorbidity Index)
- v0.1.0 legacy implementation
- v0.2.0 current normalized implementation

Documentation:
- Health scoring methodology
- Risk assessment methodology  
- Comorbidity scoring methodology
- Validation audit results

License: MIT
Website: https://preacthealth.com"

echo "  ✓ Initial commit created"
echo ""

# Show commit
echo "Recent commit:"
git log --oneline -1
echo ""

# Count files
FILE_COUNT=$(git ls-files | wc -l)
echo "Total files in repository: $FILE_COUNT"
echo ""

echo "=== Setup Complete! ==="
echo ""
echo "📋 Next Steps:"
echo ""
echo "1. Create GitHub Repository:"
echo "   • Go to: https://github.com/new"
echo "   • Owner: PreactDevelopment"
echo "   • Repository name: preact-health-scoring"
echo "   • Description: Open-source health scoring algorithm - quantify your health like a credit score"
echo "   • Visibility: ✅ PUBLIC"
echo "   • DO NOT check 'Add README' (we have one)"
echo "   • DO NOT check 'Add .gitignore' (we have one)"
echo "   • DO NOT check 'Choose a license' (we have MIT)"
echo ""
echo "2. Push to GitHub:"
echo "   git remote add origin git@github.com:PreactDevelopment/preact-health-scoring.git"
echo "   git branch -M main"
echo "   git push -u origin main"
echo ""
echo "3. Configure Repository Settings:"
echo "   • Add topics: health, scoring, python, healthcare, wellness, open-source"
echo "   • Enable Discussions (Settings → Features → Discussions)"
echo "   • Enable Issues (should be on by default)"
echo "   • Add repository description and website"
echo ""
echo "4. Update Website Links:"
echo "   Replace all GitHub references in preact-core/website/ files:"
echo "   https://github.com/PreactDevelopment/preact-core"
echo "   → https://github.com/PreactDevelopment/preact-health-scoring"
echo ""
echo "✅ Repository is ready to push!"
echo ""
