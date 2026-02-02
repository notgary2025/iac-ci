#!/bin/bash

# Run all unit tests for new_root
echo "Running all unit tests..."

# Run unit tests from tests/unit/ directory and any unit tests in other directories
python -m pytest tests/unit/ -v --tb=short --cov=src --cov-report=term-missing

# Also run unit tests in other directories if they exist
if [ -d "tests/pr_managers" ]; then
    echo "Running PR managers unit tests..."
    python -m pytest tests/pr_managers/ -v --tb=short -k "unit or not integration" --cov=src --cov-append --cov-report=term-missing
fi

if [ -d "tests/runners" ]; then
    echo "Running runners unit tests..."
    python -m pytest tests/runners/ -v --tb=short -k "unit or not integration" --cov=src --cov-append --cov-report=term-missing
fi

if [ -d "tests/storage" ]; then
    echo "Running storage unit tests..."
    python -m pytest tests/storage/ -v --tb=short -k "unit or not integration" --cov=src --cov-append --cov-report=term-missing
fi

echo "Unit tests completed."
