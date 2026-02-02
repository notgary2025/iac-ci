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
