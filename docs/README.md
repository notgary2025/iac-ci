# IAC-CI Documentation

Welcome to the IAC-CI project documentation. This directory contains comprehensive guides and documentation for understanding, testing, and contributing to the IAC-CI system.

## Overview

IAC-CI is an Infrastructure as Code CI system with GitHub PR comment management capabilities. The system provides a focused search functionality that only looks at tag blocks in the last line of comments using the format `###search_string### #tag1 #tag2`.

## Documentation Structure

### Core Documentation

- **[Testing Guide](testing-guide.md)** - Comprehensive guide on how to write tests and what each test suite covers
- **[Test Coverage](test-coverage.md)** - Detailed overview of test coverage across all components
- **[Docker Test Setup](docker-test-setup.md)** - Guide for running tests using Docker containers
- **[Test Examples](test-examples.md)** - Practical examples and patterns for writing tests

### Quick Start

1. **Read the Testing Guide** to understand the testing philosophy and patterns
2. **Check Test Coverage** to see what's currently tested
3. **Set Up Docker Environment** for consistent testing
4. **Use Test Examples** as templates for writing new tests

## Key Features

### Focused Search System

The IAC-CI project implements a unique focused search system:

- **Last-Line-Only**: Only searches the last non-empty line of comments
- **Tag-Based**: Uses structured tag format `###search_string### #tag1 #tag2`
- **Exact Matching**: Requires precise tag block matching
- **Tag Filtering**: Optional tag filtering with AND logic

### Test Infrastructure

- **Unit Tests**: Fast tests with mocks for individual components
- **API Tests**: Live GitHub API tests for integration scenarios
- **Integration Tests**: End-to-end tests with real services
- **Docker-Based**: Consistent testing environment using containers

## Project Structure

```
iac-ci/
├── src/                    # Source code
│   ├── pr_managers/       # PR comment management
│   ├── storage/           # Storage layer
│   └── runners/           # CI/CD runners
├── tests/                 # Test suite
│   ├── unit/             # Unit tests
│   ├── api/              # API tests
│   ├── integration/      # Integration tests
│   └── storage/          # Storage tests
├── scripts/               # Test and build scripts
├── docs/                  # Documentation (this directory)
└── Dockerfile-test        # Test environment definition
```

## Getting Started

### Prerequisites

- Docker installed and running
- AWS credentials for storage tests
- GitHub token for API tests
- Python 3.11+ (for local development)

### Running Tests

```bash
# Build test image
docker build -f Dockerfile-test -t iac-ci-test .

# Run unit tests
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

### Local Development

```bash
# Install dependencies
pip install -r requirements.txt

# Run unit tests locally
python -m pytest tests/unit/ -v --cov=src

# Run API tests (requires GitHub token)
export IAC_CI_GITHUB_TOKEN=your_token
python -m pytest tests/api/ -v
```

## Testing Philosophy

### Test Types

1. **Unit Tests (70%)**: Fast, isolated tests with mocks
2. **API Tests (20%)**: Real API integration tests
3. **Integration Tests (10%)**: End-to-end workflow tests

### Coverage Goals

- **Minimum**: 80% coverage for all modules
- **Target**: 90% coverage for core components
- **Excellence**: 95% coverage for critical paths

### Quality Standards

- **Reliability**: Tests should be deterministic and repeatable
- **Isolation**: Each test should run independently
- **Clarity**: Test names and descriptions should be self-documenting
- **Maintenance**: Tests should be easy to understand and modify

## Core Components

### GitHubPRCommentManager

The main class for managing GitHub PR comments with focused search capabilities.

**Key Features:**
- Tag-based comment identification
- Last-line-only search behavior
- CRUD operations for comments
- Rate limiting and retry logic
- Comprehensive error handling

**Test Coverage:**
- Unit tests: 95%+ coverage
- API tests: Real GitHub integration
- Integration tests: End-to-end workflows

### Storage Layer

Comprehensive storage abstraction supporting multiple storage backends.

**Components:**
- S3BaseStorage: Generic S3 operations
- TmpBucketDB: Temporary file storage
- StatefulBucketDB: Persistent artifact storage
- LambdaBucketDB: Lambda deployment storage

**Test Coverage:**
- Unit tests: 97%+ coverage
- Integration tests: Real AWS S3 testing

### Tag Management

Platform-agnostic tag management system for comment organization.

**Features:**
- Tag parsing and formatting
- Search string generation
- Tag block management
- Platform-agnostic interface

## Development Guidelines

### Writing New Tests

1. **Follow AAA Pattern**: Arrange, Act, Assert
2. **Use Descriptive Names**: Test names should describe the scenario
3. **Mock External Dependencies**: Avoid real API calls in unit tests
4. **Test Edge Cases**: Cover error conditions and boundary cases
5. **Use Fixtures**: Reusable test setup with pytest fixtures

### Code Style

- Follow PEP 8 for Python code
- Use type hints for function signatures
- Write comprehensive docstrings
- Keep functions small and focused

### Documentation

- Document all public APIs
- Include examples in docstrings
- Update documentation when changing behavior
- Use consistent formatting across docs

## Troubleshooting

### Common Issues

1. **Docker Permission Denied**: Use sudo or add user to docker group
2. **Missing Environment Variables**: Source credential files before running
3. **GitHub API Rate Limits**: Use unique search strings and implement delays
4. **AWS Permission Errors**: Ensure credentials have proper permissions

### Debugging

- Use `-vv` flag for verbose pytest output
- Check container logs with `docker logs`
- Verify environment variables in container
- Use interactive mode for debugging: `docker run -it ... /bin/bash`

## Contributing

### Contribution Process

1. Fork the repository
2. Create a feature branch
3. Write tests for new functionality
4. Ensure all tests pass
5. Update documentation
6. Submit a pull request

### Code Review Guidelines

- All changes must have tests
- Test coverage should not decrease
- Documentation should be updated
- Code should follow project standards

## Support

### Getting Help

- Check documentation first
- Review test examples for patterns
- Check existing issues for similar problems
- Create detailed bug reports when needed

### Reporting Issues

Include the following in bug reports:
- Environment details (OS, Docker version, Python version)
- Steps to reproduce
- Expected vs actual behavior
- Relevant logs and error messages

## Roadmap

### Short Term (Next Sprint)

- Improve test coverage to 85%
- Add performance benchmarks
- Enhance error handling

### Medium Term (Next Month)

- Implement chaos engineering tests
- Add security testing
- Improve documentation

### Long Term (Next Quarter)

- Achieve 95% coverage for all modules
- Add compliance testing
- Implement automated quality gates

---

For detailed information on any specific topic, please refer to the individual documentation files listed above.
