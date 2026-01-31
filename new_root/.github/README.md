# GitHub Actions for PR Managers

This directory contains GitHub Actions workflows for automatically testing the PR Managers implementation.

## Workflows

### 1. `test.yml` - Basic Test Suite
- Runs on push/PR to main/develop branches
- Tests on Python 3.10 and 3.11
- Runs unit tests with pytest
- Optional integration tests (if GITHUB_TOKEN available)

### 2. `ci.yml` - Full CI Pipeline
- Runs on push/PR to main/develop branches  
- Tests on Python 3.10 and 3.11
- Runs unit tests with pytest and JUnit XML output
- Uploads test results as artifacts
- Runs sectional tests (search, create, update, delete)
- Runs integration tests (if GITHUB_TOKEN available)

## Usage

The workflows will automatically run when:
- Code is pushed to `main` or `develop` branches
- Pull requests are created targeting `main` or `develop`

## Secrets

To enable integration tests, add `GITHUB_TOKEN` to your repository secrets.

## Test Results

- Unit tests: Always required to pass
- Integration tests: Optional (continue-on-error)
- Sectional tests: Optional (continue-on-error)
