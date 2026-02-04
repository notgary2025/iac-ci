#!/bin/bash

# Docker Test Runner for IAC-CI
# Builds Docker image and runs tests with optional credential injection

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
IMAGE_NAME="iac-ci-test"

# Default values
TEST_TYPE="all"
AWS_CREDS_FILE=""
GITHUB_CREDS_FILE=""
REBUILD=false

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

usage() {
    echo "Usage: $0 [OPTIONS]"
    echo ""
    echo "Options:"
    echo "  --unit              Run only unit tests (no credentials needed)"
    echo "  --integration       Run only integration tests (credentials required)"
    echo "  --all               Run all tests (default)"
    echo "  --aws-creds FILE    Path to AWS credentials file (export format)"
    echo "  --github-creds FILE Path to GitHub credentials file (export format)"
    echo "  --rebuild           Force rebuild of Docker image"
    echo "  -h, --help          Show this help message"
    echo ""
    echo "Examples:"
    echo "  # Run unit tests only (no credentials needed)"
    echo "  $0 --unit"
    echo ""
    echo "  # Run all tests with credentials"
    echo "  $0 --all \\"
    echo "      --aws-creds /tmp/.credentials/aws/iam-test-user-2a.txt \\"
    echo "      --github-creds /tmp/.credentials/github/tokens/exports.env"
    exit 1
}

log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --unit)
            TEST_TYPE="unit"
            shift
            ;;
        --integration)
            TEST_TYPE="integration"
            shift
            ;;
        --all)
            TEST_TYPE="all"
            shift
            ;;
        --aws-creds)
            AWS_CREDS_FILE="$2"
            shift 2
            ;;
        --github-creds)
            GITHUB_CREDS_FILE="$2"
            shift 2
            ;;
        --rebuild)
            REBUILD=true
            shift
            ;;
        -h|--help)
            usage
            ;;
        *)
            log_error "Unknown option: $1"
            usage
            ;;
    esac
done

# Parse credentials file and extract environment variables
parse_creds_file() {
    local file="$1"
    local env_args=""
    
    if [[ -f "$file" ]]; then
        while IFS= read -r line || [[ -n "$line" ]]; do
            # Skip empty lines and comments
            [[ -z "$line" || "$line" =~ ^# ]] && continue
            
            # Match export VAR=value pattern
            if [[ "$line" =~ ^export[[:space:]]+([A-Za-z_][A-Za-z0-9_]*)=(.*)$ ]]; then
                var_name="${BASH_REMATCH[1]}"
                var_value="${BASH_REMATCH[2]}"
                # Remove surrounding quotes if present
                var_value="${var_value%\"}"
                var_value="${var_value#\"}"
                var_value="${var_value%\'}"
                var_value="${var_value#\'}"
                env_args="$env_args -e $var_name=$var_value"
            fi
        done < "$file"
    fi
    
    echo "$env_args"
}

# Build Docker image
build_image() {
    log_info "Building Docker image: $IMAGE_NAME"
    
    cd "$PROJECT_DIR"
    
    if [[ "$REBUILD" == "true" ]]; then
        docker build --no-cache -f Dockerfile-test -t "$IMAGE_NAME" .
    else
        docker build -f Dockerfile-test -t "$IMAGE_NAME" .
    fi
    
    log_info "Docker image built successfully"
}

# Run tests in Docker
run_tests() {
    local test_script=""
    local docker_env_args=""
    
    # Determine test script
    case $TEST_TYPE in
        unit)
            test_script="/app/scripts/run-unit-tests.sh"
            log_info "Running unit tests (no credentials required)"
            ;;
        integration)
            test_script="/app/scripts/run-pr-runners-test.sh"
            log_info "Running integration tests"
            ;;
        all)
            test_script="/app/scripts/run-all-tests.sh"
            log_info "Running all tests"
            ;;
    esac
    
    # Parse AWS credentials
    if [[ -n "$AWS_CREDS_FILE" ]]; then
        if [[ -f "$AWS_CREDS_FILE" ]]; then
            log_info "Loading AWS credentials from: $AWS_CREDS_FILE"
            docker_env_args="$docker_env_args $(parse_creds_file "$AWS_CREDS_FILE")"
        else
            log_error "AWS credentials file not found: $AWS_CREDS_FILE"
            exit 1
        fi
    elif [[ "$TEST_TYPE" != "unit" ]]; then
        log_warn "No AWS credentials provided - storage integration tests may fail"
    fi
    
    # Parse GitHub credentials
    if [[ -n "$GITHUB_CREDS_FILE" ]]; then
        if [[ -f "$GITHUB_CREDS_FILE" ]]; then
            log_info "Loading GitHub credentials from: $GITHUB_CREDS_FILE"
            docker_env_args="$docker_env_args $(parse_creds_file "$GITHUB_CREDS_FILE")"
        else
            log_error "GitHub credentials file not found: $GITHUB_CREDS_FILE"
            exit 1
        fi
    elif [[ "$TEST_TYPE" != "unit" ]]; then
        log_warn "No GitHub credentials provided - PR manager integration tests may fail"
    fi
    
    # Run Docker container
    log_info "Starting test container..."
    echo ""
    
    # shellcheck disable=SC2086
    docker run --rm $docker_env_args "$IMAGE_NAME" "$test_script"
    
    local exit_code=$?
    
    echo ""
    if [[ $exit_code -eq 0 ]]; then
        log_info "All tests passed!"
    else
        log_error "Tests failed with exit code: $exit_code"
    fi
    
    return $exit_code
}

# Main
main() {
    log_info "IAC-CI Docker Test Runner"
    log_info "Test type: $TEST_TYPE"
    echo ""
    
    # Build image
    build_image
    
    echo ""
    
    # Run tests
    run_tests
}

main
