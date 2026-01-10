#!/bin/bash
# Script to rebuild base.iac-ci-system-lambda.zip with Python 3.11
# This script uses Docker to build the base artifact with Python 3.11 packages

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_ROOT"

echo "=========================================="
echo "Rebuilding base.iac-ci-system-lambda.zip"
echo "with Python 3.11 and upgraded packages"
echo "=========================================="

# Clean up any existing temp files
TMP_BUILD_DIR="/tmp/base-build-$$"
rm -rf $TMP_BUILD_DIR
mkdir -p $TMP_BUILD_DIR

# Docker configuration
DOCKER_TEMP_IMAGE="base-build-$(date +%s)"
PYTHON_VERSION="3.11"

echo "Building base artifact in Docker container with Python $PYTHON_VERSION..."

# Create a simple Dockerfile for building the base artifact
cat > $TMP_BUILD_DIR/Dockerfile <<EOF
FROM public.ecr.aws/docker/library/python:${PYTHON_VERSION} as build

ENV PYTHON_RELEASE=${PYTHON_VERSION}
ENV BUILD_DIR=/var/tmp/build

RUN mkdir -p \$BUILD_DIR

RUN /bin/bash -c "cd \$BUILD_DIR && \
    python3 -m venv \$BUILD_DIR/venv && \
    source \$BUILD_DIR/venv/bin/activate && \
    pip install --upgrade pip"

COPY base-requirements.txt /tmp/requirements.txt

WORKDIR \$BUILD_DIR/venv/lib/python\${PYTHON_RELEASE}/site-packages

RUN /bin/bash -c "source \$BUILD_DIR/venv/bin/activate && \
    pip3 install --upgrade pip && \
    pip3 install -r /tmp/requirements.txt"

RUN mv \$BUILD_DIR/venv/lib/python\${PYTHON_RELEASE}/site-packages \$BUILD_DIR/app

FROM public.ecr.aws/docker/library/alpine:3.18.4

ENV BUILD_DIR=/var/tmp/build

RUN apk add --no-cache zip && \
    rm -rf /var/cache/apk/*

COPY --from=build \$BUILD_DIR/app \$BUILD_DIR/app

WORKDIR \$BUILD_DIR/app

RUN zip -r /tmp/base.iac-ci-system-lambda.zip . && \
    echo "Base artifact created successfully" && \
    find . -name "*.pyc" -exec file {} \; 2>/dev/null | head -3 || true
EOF

# Copy requirements file
cp artifacts/base-requirements.txt $TMP_BUILD_DIR/base-requirements.txt

# Detect if we need sudo for docker
if docker ps &> /dev/null; then
    DOCKER_CMD="docker"
elif sudo docker ps &> /dev/null; then
    DOCKER_CMD="sudo docker"
    echo "Using sudo for Docker commands"
else
    echo "❌ Docker is not accessible. Please configure Docker permissions."
    rm -rf $TMP_BUILD_DIR
    exit 1
fi

# Build Docker image
echo "Building Docker image..."
$DOCKER_CMD build -t $DOCKER_TEMP_IMAGE $TMP_BUILD_DIR || {
    echo "❌ Docker build failed. Make sure Docker is running and you have permissions."
    rm -rf $TMP_BUILD_DIR
    exit 1
}

# Create container and extract zip file
echo "Extracting built artifact..."
$DOCKER_CMD create --name ${DOCKER_TEMP_IMAGE}-container $DOCKER_TEMP_IMAGE || {
    echo "❌ Failed to create container"
    $DOCKER_CMD rmi $DOCKER_TEMP_IMAGE 2>/dev/null || true
    rm -rf $TMP_BUILD_DIR
    exit 1
}

$DOCKER_CMD cp ${DOCKER_TEMP_IMAGE}-container:/tmp/base.iac-ci-system-lambda.zip $TMP_BUILD_DIR/base.iac-ci-system-lambda.zip || {
    echo "❌ Failed to copy artifact from container"
    $DOCKER_CMD rm ${DOCKER_TEMP_IMAGE}-container
    $DOCKER_CMD rmi $DOCKER_TEMP_IMAGE 2>/dev/null || true
    rm -rf $TMP_BUILD_DIR
    exit 1
}

# Verify the artifact
if [ -f "$TMP_BUILD_DIR/base.iac-ci-system-lambda.zip" ]; then
    # Check Python version in bytecode
    echo ""
    echo "Verifying Python version in artifact..."
    unzip -q -o $TMP_BUILD_DIR/base.iac-ci-system-lambda.zip -d $TMP_BUILD_DIR/extract 2>/dev/null || true
    if [ -d "$TMP_BUILD_DIR/extract" ]; then
        echo "Python bytecode versions found:"
        find $TMP_BUILD_DIR/extract -name "*.pyc" -exec file {} \; 2>/dev/null | grep -o "python [0-9.]*" | sort -u | head -5 || echo "No .pyc files found (packages may be source-only)"
    fi
    rm -rf $TMP_BUILD_DIR/extract
    
    # Backup old artifact
    if [ -f "artifacts/base.iac-ci-system-lambda.zip" ]; then
        mv artifacts/base.iac-ci-system-lambda.zip artifacts/base.iac-ci-system-lambda.zip.backup
        echo "Backed up old artifact to artifacts/base.iac-ci-system-lambda.zip.backup"
    fi
    
    # Copy new artifact
    cp $TMP_BUILD_DIR/base.iac-ci-system-lambda.zip artifacts/base.iac-ci-system-lambda.zip
    echo ""
    echo "✅ Successfully rebuilt base.iac-ci-system-lambda.zip"
    ls -lh artifacts/base.iac-ci-system-lambda.zip
else
    echo "❌ Failed to build base artifact"
    docker rm ${DOCKER_TEMP_IMAGE}-container
    docker rmi $DOCKER_TEMP_IMAGE 2>/dev/null || true
    rm -rf $TMP_BUILD_DIR
    exit 1
fi

# Cleanup
$DOCKER_CMD rm ${DOCKER_TEMP_IMAGE}-container
$DOCKER_CMD rmi $DOCKER_TEMP_IMAGE 2>/dev/null || true
rm -rf $TMP_BUILD_DIR

echo "=========================================="
echo "Base artifact rebuild complete!"
echo "=========================================="
