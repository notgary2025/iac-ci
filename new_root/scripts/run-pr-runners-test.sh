#!/bin/bash

# Run PR managers and runners integration tests
echo "Running PR managers and runners integration tests..."

# Check if GitHub token is available
if [ -z "$GITHUB_TOKEN" ] && [ -z "$IAC_CI_GITHUB_TOKEN" ]; then
    echo "Warning: GitHub token not found in environment variables."
    echo "Tests requiring GitHub API access may fail."
    echo "Set GITHUB_TOKEN or IAC_CI_GITHUB_TOKEN environment variable."
fi

# Run PR managers integration tests
if [ -d "tests/pr_managers" ]; then
    echo "Running PR managers integration tests..."
    python -m pytest tests/pr_managers/ -v --tb=short -k "integration" --cov=src --cov-report=term-missing
else
    echo "No PR managers tests found."
fi

# Run runners integration tests
if [ -d "tests/runners" ]; then
    echo "Running runners integration tests..."
    python -m pytest tests/runners/ -v --tb=short -k "integration" --cov=src --cov-append --cov-report=term-missing
else
    echo "No runners tests found."
fi

# Also run any integration tests in the main integration directory
if [ -d "tests/integration" ]; then
    echo "Running general integration tests..."
    python -m pytest tests/integration/ -v --tb=short --cov=src --cov-append --cov-report=term-missing
fi

echo "PR runners integration tests completed."
