#!/bin/bash
# Master script to rebuild all artifacts with Python 3.11
# Run this script to rebuild all artifacts in the correct order

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=========================================="
echo "Python 3.11 Artifact Rebuild Process"
echo "=========================================="
echo ""

# Check if Docker is available
if command -v docker &> /dev/null; then
    if docker ps &> /dev/null; then
        DOCKER_CMD="docker"
    elif sudo docker ps &> /dev/null; then
        DOCKER_CMD="sudo docker"
        echo "Note: Using sudo for Docker commands"
    else
        echo "❌ Docker is not accessible. Please configure Docker permissions."
        exit 1
    fi
else
    echo "❌ Docker is not installed. Please install Docker first."
    exit 1
fi

export DOCKER_CMD

# Step 1: Rebuild base artifact
echo "=========================================="
echo "Step 1/4: Rebuilding base.iac-ci-system-lambda.zip"
echo "=========================================="
if [ -f "artifacts/rebuild-base.sh" ]; then
    # Temporarily override docker command in the script if needed
    if [ "$DOCKER_CMD" = "sudo docker" ]; then
        sed -i 's/docker /sudo docker /g' artifacts/rebuild-base.sh
        ./artifacts/rebuild-base.sh
        git checkout artifacts/rebuild-base.sh 2>/dev/null || sed -i 's/sudo docker /docker /g' artifacts/rebuild-base.sh
    else
        ./artifacts/rebuild-base.sh
    fi
else
    echo "❌ rebuild-base.sh not found"
    exit 1
fi

echo ""
echo "Step 1 complete. Press Enter to continue to Step 2, or Ctrl+C to stop..."
read

# Step 2: Rebuild executors artifact
echo "=========================================="
echo "Step 2/4: Rebuilding iac-ci-executors.zip"
echo "=========================================="
cd deployment/2-lambda-and-codebuild-executors

# Set up environment if not already set
export BASE_DIR_EXECUTORS=${BASE_DIR_EXECUTORS:-/tmp/iac-ci-build-executors}
export LAMBDA_PKG_NAME=${LAMBDA_PKG_NAME:-base}
export DOCKER_TEMP_IMAGE=${DOCKER_TEMP_IMAGE:-temp-lambda-executors-$(date +%s)}
export DOCKERFILE_LAMBDA=${DOCKERFILE_LAMBDA:-Dockerfile}

if [ -f "create-zip.sh" ]; then
    # Update docker commands if using sudo
    if [ "$DOCKER_CMD" = "sudo docker" ]; then
        sed -i 's/docker /sudo docker /g' create-zip.sh
        ./create-zip.sh
        git checkout create-zip.sh 2>/dev/null || sed -i 's/sudo docker /docker /g' create-zip.sh
    else
        ./create-zip.sh
    fi
    
    if [ -f "/tmp/iac-ci-executors.zip" ]; then
        cp /tmp/iac-ci-executors.zip ../../artifacts/iac-ci-executors.zip
        echo "✅ Successfully rebuilt iac-ci-executors.zip"
        ls -lh ../../artifacts/iac-ci-executors.zip
    else
        echo "❌ Failed to build iac-ci-executors.zip"
        exit 1
    fi
else
    echo "❌ create-zip.sh not found"
    exit 1
fi

cd ../..
echo ""
echo "Step 2 complete. Press Enter to continue to Step 3, or Ctrl+C to stop..."
read

# Step 3: Rebuild trigger stepf artifact
echo "=========================================="
echo "Step 3/4: Rebuilding iac-ci-lambda_trigger_stepf.zip"
echo "=========================================="
cd deployment/6-trigger-stepf/lambda

export PYTHON_VERSION=3.11
export PYTHON_RELEASE=3.11
export LAMBDA_PKG_NAME=iac-ci-lambda_trigger_stepf
export CODEBUILD_ENV=false  # Build locally, don't upload to S3

if [ -f "docker-to-lambda.sh" ]; then
    # Build directly with Docker instead of using the script that uploads to S3
    echo "Building trigger stepf Lambda package..."
    
    # Create src.tar.gz if it doesn't exist
    if [ ! -f "src.tar.gz" ]; then
        if [ -f "base.src.tar.gz" ] && [ -d "src" ]; then
            CWD=$(pwd)
            rm -rf /tmp/trigger_src
            mkdir /tmp/trigger_src
            tar xvfz base.src.tar.gz -C /tmp/trigger_src
            cp -rp src/app.py /tmp/trigger_src
            cd /tmp/trigger_src && tar cvfz $CWD/src.tar.gz .
            cd $CWD
        fi
    fi
    
    # Build with Docker
    $DOCKER_CMD build \
        --build-arg pkg_name=$LAMBDA_PKG_NAME \
        --build-arg python_release=$PYTHON_RELEASE \
        --build-arg python_version=$PYTHON_VERSION \
        --build-arg share_dir=/var/tmp/share \
        --build-arg lambda_pkg_dir=package/lambda \
        -t temp-trigger-stepf . \
        -f Dockerfile || exit 9
    
    # Extract the zip file
    CONTAINER_NAME="temp-trigger-container-$(date +%s)"
    $DOCKER_CMD create --name $CONTAINER_NAME temp-trigger-stepf || exit 5
    $DOCKER_CMD cp $CONTAINER_NAME:/var/tmp/share/package/lambda/${LAMBDA_PKG_NAME}.zip \
        ../../../artifacts/${LAMBDA_PKG_NAME}.zip || exit 6
    $DOCKER_CMD rm $CONTAINER_NAME
    $DOCKER_CMD rmi temp-trigger-stepf 2>/dev/null || true
    
    if [ -f "../../../artifacts/${LAMBDA_PKG_NAME}.zip" ]; then
        echo "✅ Successfully rebuilt ${LAMBDA_PKG_NAME}.zip"
        ls -lh ../../../artifacts/${LAMBDA_PKG_NAME}.zip
    else
        echo "❌ Failed to build ${LAMBDA_PKG_NAME}.zip"
        exit 1
    fi
else
    echo "❌ docker-to-lambda.sh not found"
    exit 1
fi

cd ../../..
echo ""
echo "Step 3 complete. Press Enter to continue to Step 4, or Ctrl+C to stop..."
read

# Step 4: Rebuild main iac-ci.zip
echo "=========================================="
echo "Step 4/4: Rebuilding iac-ci.zip"
echo "=========================================="
if [ -f "bin/pkgcode-iac-ci.sh" ]; then
    ./bin/pkgcode-iac-ci.sh
    
    if [ -f "/tmp/iac-ci.zip" ]; then
        cp /tmp/iac-ci.zip artifacts/iac-ci.zip
        echo "✅ Successfully rebuilt iac-ci.zip"
        ls -lh artifacts/iac-ci.zip
    else
        echo "❌ Failed to build iac-ci.zip"
        exit 1
    fi
else
    echo "❌ pkgcode-iac-ci.sh not found"
    exit 1
fi

echo ""
echo "=========================================="
echo "All artifacts rebuilt successfully!"
echo "=========================================="
echo ""
echo "Artifact sizes:"
ls -lh artifacts/*.zip | grep -E "(base|iac-ci-executors|iac-ci-lambda_trigger|iac-ci\.zip$)"
echo ""
echo "To verify Python versions, run:"
echo "  unzip -q -o artifacts/base.iac-ci-system-lambda.zip -d /tmp/check && find /tmp/check -name '*.pyc' -exec file {} \; | grep -o 'python [0-9.]*' | sort -u && rm -rf /tmp/check"


