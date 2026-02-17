#!/bin/bash

# Script to complete Git setup and push to GitHub
# Run this from /home/codespace/preact-health-scoring

echo "=== Preact Health Scoring - Git Setup & Push Script ==="
echo ""

# Check if we're in the right directory
if [ ! -f "README.md" ] || [ ! -d "preact/health_scorer" ]; then
    echo "ERROR: Must run this script from /home/codespace/preact-health-scoring"
    exit 1
fi

echo "✓ Directory check passed"
echo ""

# Configure git if needed
echo "Configuring git..."
git config user.name "Erik Renz" || git config --global user.name "Erik Renz"
git config user.email "erik@preacthealth.com" || git config --global user.email "erik@preacthealth.com"
echo "✓ Git configuration complete"
echo ""

# Stage all files
echo "Staging files..."
git add -A
echo "✓ All files staged"
echo ""

# Show what will be committed
echo "Files to be committed:"
git status --short
echo ""

# Commit
echo "Creating initial commit..."
git commit -m "Initial commit: Preact Health Scoring Algorithm v0.2.0

- Complete health scoring system with v0.1.0 and v0.2.0 implementations
- Health factor, risk factor, and comorbidity scoring modules
- Comprehensive documentation
- MIT License
- Production-ready code from preacthealth.com"
echo "✓ Initial commit created"
echo ""

# Show commit
git log --oneline -1
echo ""

echo "=== Next Steps ==="
echo ""
echo "1. Create a new repository on GitHub:"
echo "   Go to: https://github.com/PreactDevelopment"
echo "   Click: 'New repository'"
echo "   Name: preact-health-scoring"
echo "   Description: Open-source health scoring algorithm - quantify your health like a credit score"
echo "   Visibility: PUBLIC"
echo "   DO NOT initialize with README (we already have one)"
echo ""
echo "2. After creating the repo, run these commands:"
echo "   git remote add origin https://github.com/PreactDevelopment/preact-health-scoring.git"
echo "   git branch -M main"
echo "   git push -u origin main"
echo ""
echo "3. Configure repository on GitHub:"
echo "   - Add topics: health, scoring, open-source, python, healthcare, wellness"
echo "   - Enable Discussions"
echo "   - Enable Issues"
echo ""
echo "Repository is ready to push!"
