#!/bin/bash

# Run storage integration tests
echo "Running storage integration tests..."

# Check if AWS credentials are available
if [ -z "$AWS_ACCESS_KEY_ID" ] || [ -z "$AWS_SECRET_ACCESS_KEY" ]; then
    echo "Warning: AWS credentials not found in environment variables."
    echo "Storage integration tests requiring AWS access may fail."
    echo "Set AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, and AWS_DEFAULT_REGION environment variables."
fi

# Run storage integration tests
if [ -d "tests/storage/integration" ]; then
    echo "Running storage integration tests..."
    python -m pytest tests/storage/integration/ -v --tb=short --cov=src --cov-report=term-missing
else
    echo "No storage integration tests found in tests/storage/integration/"
fi

# Also run storage tests with integration keyword
if [ -d "tests/storage" ]; then
    echo "Running storage tests marked as integration..."
    python -m pytest tests/storage/ -v --tb=short -k "integration" --cov=src --cov-append --cov-report=term-missing
fi

echo "Storage integration tests completed."
