# Docker Test Setup Guide

This guide covers how to set up and run tests using Docker for the IAC-CI project.

## Overview

The IAC-CI project uses Docker containers to provide a consistent, isolated testing environment. This ensures tests run the same way across different machines and environments.

## Docker Configuration

### Dockerfile-test

The test environment is defined in `Dockerfile-test`:

```dockerfile
# Unified Test Dockerfile for new_root
FROM python:3.11-slim

# Install system dependencies
RUN apt-get update && apt-get install -y \
    awscli \
    curl \
    unzip \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements and install Python dependencies
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r /app/requirements.txt

# Copy source code and tests
COPY src/ /app/src/
COPY tests/ /app/tests/
COPY scripts/ /app/scripts/

# Set Python path
ENV PYTHONPATH=/app

# Default command - run all tests
CMD ["/app/scripts/run-all-tests.sh"]
```

### Key Components

1. **Base Image**: Python 3.11-slim for minimal size
2. **System Dependencies**: AWS CLI, curl, unzip, gcc
3. **Python Dependencies**: Installed from requirements.txt
4. **Application Code**: Source, tests, and scripts copied into container
5. **Environment**: PYTHONPATH set to /app

## Building the Test Image

### Build Command

```bash
# Build the test image
docker build -f Dockerfile-test -t iac-ci-test .

# Build with no cache (force rebuild)
docker build --no-cache -f Dockerfile-test -t iac-ci-test .
```

### Image Contents

The test image includes:
- Python 3.11 runtime environment
- All project dependencies
- Complete source code
- Test suite and scripts
- AWS CLI for integration tests

## Running Tests

### Prerequisites

1. **Docker Installed**: Ensure Docker is running
2. **Credentials Available**: AWS and GitHub tokens accessible
3. **Sufficient Permissions**: Docker daemon access

### Environment Variables

The test container requires these environment variables:

```bash
# AWS Credentials
AWS_ACCESS_KEY_ID=your_access_key
AWS_SECRET_ACCESS_KEY=your_secret_key
AWS_DEFAULT_REGION=us-east-1

# GitHub Tokens
IAC_CI_GITHUB_TOKEN=your_github_token
GITHUB_TOKEN=alternative_github_token
```

### Test Execution Commands

#### Run Unit Tests Only

```bash
# Source credentials and run unit tests
source /tmp/.credentials/aws/iam-test-user-2a.txt
source /tmp/.credentials/github/williamwu/config0-tf-pull-pr.token.env

sudo docker run --rm \
  -e AWS_ACCESS_KEY_ID \
  -e AWS_SECRET_ACCESS_KEY \
  -e AWS_DEFAULT_REGION \
  -e IAC_CI_GITHUB_TOKEN \
  -e GITHUB_TOKEN \
  iac-ci-test ./scripts/run-unit-tests.sh
```

#### Run All Tests

```bash
# Source credentials and run complete test suite
source /tmp/.credentials/aws/iam-test-user-2a.txt
source /tmp/.credentials/github/williamwu/config0-tf-pull-pr.token.env

sudo docker run --rm \
  -e AWS_ACCESS_KEY_ID \
  -e AWS_SECRET_ACCESS_KEY \
  -e AWS_DEFAULT_REGION \
  -e IAC_CI_GITHUB_TOKEN \
  -e GITHUB_TOKEN \
  iac-ci-test ./scripts/run-all-tests.sh
```

#### Run Specific Test Categories

```bash
# Run only unit tests
docker run --rm -e IAC_CI_GITHUB_TOKEN iac-ci-test python -m pytest tests/unit/ -v

# Run only API tests
docker run --rm -e IAC_CI_GITHUB_TOKEN iac-ci-test python -m pytest tests/api/ -v

# Run only integration tests
docker run --rm -e IAC_CI_GITHUB_TOKEN iac-ci-test python -m pytest tests/integration/ -v

# Run storage tests
docker run --rm -e AWS_ACCESS_KEY_ID -e AWS_SECRET_ACCESS_KEY iac-ci-test python -m pytest tests/storage/ -v
```

## Test Scripts

### run-unit-tests.sh

```bash
#!/bin/bash

# Run all unit tests for new_root
echo "Running all unit tests..."

# Run unit tests from tests/unit/ directory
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
```

### run-all-tests.sh

```bash
#!/bin/bash

# Run complete test suite for new_root
echo "Running complete test suite..."

echo "=========================================="
echo "1. Running Unit Tests"
echo "=========================================="
./scripts/run-unit-tests.sh
UNIT_EXIT_CODE=$?

echo ""
echo "=========================================="
echo "2. Running PR Runners Integration Tests"
echo "=========================================="
./scripts/run-pr-runners-test.sh
PR_RUNNERS_EXIT_CODE=$?

echo ""
echo "=========================================="
echo "3. Running Storage Integration Tests"
echo "=========================================="
./scripts/run-storage-integ-test.sh
STORAGE_EXIT_CODE=$?

echo ""
echo "=========================================="
echo "Test Summary"
echo "=========================================="
echo "Unit Tests Exit Code: $UNIT_EXIT_CODE"
echo "PR Runners Integration Tests Exit Code: $PR_RUNNERS_EXIT_CODE"
echo "Storage Integration Tests Exit Code: $STORAGE_EXIT_CODE"

# Calculate overall exit code
OVERALL_EXIT_CODE=0
if [ $UNIT_EXIT_CODE -ne 0 ] || [ $PR_RUNNERS_EXIT_CODE -ne 0 ] || [ $STORAGE_EXIT_CODE -ne 0 ]; then
    OVERALL_EXIT_CODE=1
    echo "❌ Some tests failed!"
else
    echo "✅ All tests passed!"
fi

echo "Complete test suite finished with exit code: $OVERALL_EXIT_CODE"
exit $OVERALL_EXIT_CODE
```

## Credential Management

### AWS Credentials

AWS credentials are sourced from a file:

```bash
# Source AWS credentials
source /tmp/.credentials/aws/iam-test-user-2a.txt

# This file typically contains:
# export AWS_ACCESS_KEY_ID=AKIA...
# export AWS_SECRET_ACCESS_KEY=...
# export AWS_DEFAULT_REGION=us-east-1
```

### GitHub Credentials

GitHub tokens are sourced from a separate file:

```bash
# Source GitHub credentials
source /tmp/.credentials/github/williamwu/config0-tf-pull-pr.token.env

# This file typically contains:
# export IAC_CI_GITHUB_TOKEN=ghp_...
# export GITHUB_TOKEN=ghp_...
```

### Security Considerations

1. **Never Commit Credentials**: Credential files should never be committed to version control
2. **Use Environment Variables**: Pass credentials through environment variables, not as arguments
3. **Limited Scope**: Use tokens with minimal required permissions
4. **Temporary Tokens**: Use short-lived tokens when possible
5. **Secure Storage**: Store credential files in secure locations

## Docker Run Options

### Common Options

```bash
# --rm: Remove container after exit
docker run --rm ...

# -it: Interactive mode with TTY
docker run -it ...

# -e: Environment variable
docker run -e VAR_NAME=value ...

# -v: Volume mount
docker run -v /host/path:/container/path ...

# --network: Network configuration
docker run --network host ...
```

### Example Configurations

#### Basic Test Run
```bash
docker run --rm \
  -e AWS_ACCESS_KEY_ID \
  -e AWS_SECRET_ACCESS_KEY \
  -e AWS_DEFAULT_REGION \
  -e IAC_CI_GITHUB_TOKEN \
  -e GITHUB_TOKEN \
  iac-ci-test ./scripts/run-unit-tests.sh
```

#### Interactive Debug Mode
```bash
docker run -it --rm \
  -e AWS_ACCESS_KEY_ID \
  -e AWS_SECRET_ACCESS_KEY \
  -e AWS_DEFAULT_REGION \
  -e IAC_CI_GITHUB_TOKEN \
  -e GITHUB_TOKEN \
  iac-ci-test /bin/bash
```

#### With Volume Mount (for local development)
```bash
docker run --rm \
  -e AWS_ACCESS_KEY_ID \
  -e AWS_SECRET_ACCESS_KEY \
  -e AWS_DEFAULT_REGION \
  -e IAC_CI_GITHUB_TOKEN \
  -e GITHUB_TOKEN \
  -v $(pwd)/src:/app/src \
  -v $(pwd)/tests:/app/tests \
  iac-ci-test ./scripts/run-unit-tests.sh
```

## Troubleshooting

### Common Issues

#### Permission Denied
```bash
# Error: permission denied while trying to connect to the Docker daemon
# Solution: Add user to docker group or use sudo
sudo docker run ...
```

#### Environment Variables Not Found
```bash
# Error: AWS_ACCESS_KEY_ID not found
# Solution: Ensure credentials are sourced before running
source /tmp/.credentials/aws/iam-test-user-2a.txt
source /tmp/.credentials/github/williamwu/config0-tf-pull-pr.token.env
```

#### Image Not Found
```bash
# Error: Unable to find image 'iac-ci-test:latest'
# Solution: Build the image first
docker build -f Dockerfile-test -t iac-ci-test .
```

#### Container Exit Codes

| Exit Code | Meaning | Solution |
|-----------|---------|----------|
| 0 | Success | Tests passed |
| 1 | Test Failure | Check test output for failures |
| 125 | Docker Error | Check Docker daemon status |
| 126 | Command Not Found | Verify script paths |
| 127 | File Not Found | Check file permissions |

### Debugging Techniques

#### Verbose Output
```bash
# Run with verbose pytest output
docker run --rm -e IAC_CI_GITHUB_TOKEN iac-ci-test python -m pytest tests/ -vv
```

#### Container Shell Access
```bash
# Get shell access to container for debugging
docker run -it --rm -e IAC_CI_GITHUB_TOKEN iac-ci-test /bin/bash
```

#### Log Inspection
```bash
# View container logs
docker logs <container_id>
```

#### Environment Verification
```bash
# Check environment variables in container
docker run --rm -e IAC_CI_GITHUB_TOKEN iac-ci-test env | grep -E "(AWS|GITHUB)"
```

## Performance Considerations

### Image Size Optimization

1. **Use Slim Base Images**: Already using python:3.11-slim
2. **Multi-stage Builds**: Could be implemented for smaller images
3. **Clean Package Cache**: Already implemented with `rm -rf /var/lib/apt/lists/*`

### Test Execution Performance

1. **Parallel Testing**: Use pytest-xdist for parallel execution
2. **Test Selection**: Run only relevant tests for changes
3. **Caching**: Cache dependencies between runs

### Resource Limits

```bash
# Limit memory usage
docker run --memory=2g --rm iac-ci-test ./scripts/run-unit-tests.sh

# Limit CPU usage
docker run --cpus=2 --rm iac-ci-test ./scripts/run-unit-tests.sh
```

## CI/CD Integration

### GitHub Actions Example

```yaml
name: Docker Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
    - uses: actions/checkout@v2
    
    - name: Build test image
      run: docker build -f Dockerfile-test -t iac-ci-test .
    
    - name: Run tests
      env:
        AWS_ACCESS_KEY_ID: ${{ secrets.AWS_ACCESS_KEY_ID }}
        AWS_SECRET_ACCESS_KEY: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
        IAC_CI_GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
      run: |
        docker run --rm \
          -e AWS_ACCESS_KEY_ID \
          -e AWS_SECRET_ACCESS_KEY \
          -e IAC_CI_GITHUB_TOKEN \
          iac-ci-test ./scripts/run-unit-tests.sh
```

### Jenkins Pipeline Example

```groovy
pipeline {
    agent any
    
    stages {
        stage('Build Test Image') {
            steps {
                sh 'docker build -f Dockerfile-test -t iac-ci-test .'
            }
        }
        
        stage('Run Tests') {
            environment {
                AWS_ACCESS_KEY_ID = credentials('aws-access-key')
                AWS_SECRET_ACCESS_KEY = credentials('aws-secret-key')
                IAC_CI_GITHUB_TOKEN = credentials('github-token')
            }
            steps {
                sh '''
                    docker run --rm \
                      -e AWS_ACCESS_KEY_ID \
                      -e AWS_SECRET_ACCESS_KEY \
                      -e IAC_CI_GITHUB_TOKEN \
                      iac-ci-test ./scripts/run-unit-tests.sh
                '''
            }
        }
    }
}
```

## Best Practices

### Security
1. **Minimal Base Images**: Use slim images to reduce attack surface
2. **Non-Root User**: Run tests as non-root user when possible
3. **Secret Management**: Never hardcode credentials in Dockerfile
4. **Image Scanning**: Scan images for vulnerabilities

### Performance
1. **Layer Caching**: Structure Dockerfile to maximize layer caching
2. **Parallel Execution**: Use multiple containers for parallel testing
3. **Resource Limits**: Set appropriate memory and CPU limits
4. **Cleanup**: Always use --rm flag to clean up containers

### Maintainability
1. **Version Tags**: Tag images with version numbers
2. **Documentation**: Document all environment variables and requirements
3. **Consistent Naming**: Use consistent naming for images and containers
4. **Health Checks**: Implement health checks for long-running containers
