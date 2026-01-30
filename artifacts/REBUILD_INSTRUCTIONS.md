# Artifact Rebuild Instructions

This document describes how to rebuild all artifacts after the Python 3.11 migration.

## Prerequisites

1. Docker must be installed and running
2. You must have permissions to run Docker commands (either be in docker group or use sudo)
3. All code files have been updated to Python 3.11 (already completed)

## Build Order

**IMPORTANT**: Build artifacts in this order:

1. `base.iac-ci-system-lambda.zip` - Base artifact with Python 3.11 packages
2. `iac-ci-executors.zip` - Lambda executor package
3. `iac-ci-lambda_trigger_stepf.zip` - Step function trigger Lambda package  
4. `iac-ci.zip` - Main system Lambda package (depends on base artifact)

## Step 1: Rebuild base.iac-ci-system-lambda.zip

```bash
cd /opt/config0/authoring/iac-ci
./artifacts/rebuild-base.sh
```

This script will:
- Use Docker with Python 3.11 to install all packages from `artifacts/base-requirements.txt`
- Create a zip file with all site-packages
- Backup the old artifact
- Replace `artifacts/base.iac-ci-system-lambda.zip` with the new Python 3.11 version

## Step 2: Rebuild iac-ci-executors.zip

```bash
cd /opt/config0/authoring/iac-ci/deployment/2-lambda-and-codebuild-executors
export BASE_DIR_EXECUTORS=/tmp/iac-ci-build-executors
export LAMBDA_PKG_NAME=base
export DOCKER_TEMP_IMAGE=temp-lambda-executors
./create-zip.sh
cp /tmp/iac-ci-executors.zip ../artifacts/iac-ci-executors.zip
```

Or if you have environment variables set up:
```bash
source /tmp/.build_executors_vars.env  # if this file exists
./create-zip.sh
cp /tmp/iac-ci-executors.zip ../artifacts/iac-ci-executors.zip
```

## Step 3: Rebuild iac-ci-lambda_trigger_stepf.zip

```bash
cd /opt/config0/authoring/iac-ci/deployment/6-trigger-stepf/lambda
export PYTHON_VERSION=3.11
export PYTHON_RELEASE=3.11
export LAMBDA_PKG_NAME=iac-ci-lambda_trigger_stepf
export S3_BUCKET=your-bucket-name  # Set if needed
export CODEBUILD_ENV=false  # Set to false for local build
./docker-to-lambda.sh
# The script will create the zip file - copy it to artifacts/
# Note: You may need to modify the script to save locally instead of uploading to S3
```

For local testing without S3 upload, you can modify the script or extract manually:
```bash
cd /opt/config0/authoring/iac-ci/deployment/6-trigger-stepf/lambda
export PYTHON_VERSION=3.11
docker build --build-arg python_version=3.11 --build-arg python_release=3.11 \
  --build-arg pkg_name=iac-ci-lambda_trigger_stepf -t temp-trigger-stepf .
docker create --name temp-container temp-trigger-stepf
docker cp temp-container:/var/tmp/share/package/lambda/iac-ci-lambda_trigger_stepf.zip \
  ../../../artifacts/iac-ci-lambda_trigger_stepf.zip
docker rm temp-container
docker rmi temp-trigger-stepf
```

## Step 4: Rebuild iac-ci.zip

```bash
cd /opt/config0/authoring/iac-ci
bin/pkgcode-iac-ci.sh
cp /tmp/iac-ci.zip artifacts/iac-ci.zip
```

This script will:
- Extract the updated `base.iac-ci-system-lambda.zip`
- Copy all files from `src/` directory
- Create a new `iac-ci.zip` with Python 3.11 packages

## Verification

After rebuilding all artifacts, verify they contain Python 3.11 bytecode:

```bash
# Check base artifact
unzip -q -o artifacts/base.iac-ci-system-lambda.zip -d /tmp/check-base
find /tmp/check-base -name "*.pyc" -exec file {} \; | grep -o "python [0-9.]*" | sort -u
# Should show: python 3.11

# Check executors artifact
unzip -q -o artifacts/iac-ci-executors.zip -d /tmp/check-exec
find /tmp/check-exec -name "*.pyc" -exec file {} \; | grep -o "python [0-9.]*" | sort -u
# Should show: python 3.11

rm -rf /tmp/check-base /tmp/check-exec
```

## Troubleshooting

1. **Docker permission denied**: Add your user to the docker group or use `sudo`
2. **Package installation fails**: Check that `artifacts/base-requirements.txt` has valid package names and versions
3. **Build fails**: Check Docker logs: `docker logs <container-name>`
4. **Artifact too large**: Some packages may need to be excluded or optimized

## Notes

- Old artifacts are backed up (base artifact backup is automatic)
- All artifacts are built using Docker with Python 3.11 base images
- The base artifact is ~35MB and takes several minutes to build
- Make sure you have sufficient disk space (at least 1GB free in /tmp)


