#!/bin/bash
# check_no_script_run.sh
# Verifies that no scripts are using the legacy "script" execution mode for worker_bot.
# Regressions to avoid: "python worker/worker_bot.py"

FORBIDDEN_PATTERNS=(
    "python worker/worker_bot.py"
    "python3 worker/worker_bot.py"
    "python ./worker/worker_bot.py"
    "python3 ./worker/worker_bot.py"
)

FOUND_ERRORS=0

echo "🔍 Scanning for forbidden legacy execution patterns..."

for pattern in "${FORBIDDEN_PATTERNS[@]}"; do
    # Exclude this script itself and git directory
    top_dir=$(git rev-parse --show-toplevel 2>/dev/null || pwd)
    matches=$(grep -r "$pattern" "$top_dir" \
        --exclude="check_no_script_run.sh" \
        --exclude-dir=".git" \
        --exclude-dir=".gemini" \
        --exclude-dir="__pycache__" \
        --exclude="*.md" \
        2>/dev/null)
    
    if [ -n "$matches" ]; then
        echo "❌ Found forbidden pattern: '$pattern'"
        echo "$matches"
        FOUND_ERRORS=1
    fi
done

if [ $FOUND_ERRORS -eq 0 ]; then
    echo "✅ No legacy execution patterns found. System is clean."
    exit 0
else
    echo "⚠️  Legacy execution patterns detected! Please fix them."
    exit 1
fi
