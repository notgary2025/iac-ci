# IAC-CI Testing Guide

This guide covers how to write tests for the IAC-CI project and what each test suite covers.

## Overview

The IAC-CI project uses a comprehensive testing strategy with three main test types:

1. **Unit Tests** - Fast tests with mocks for individual components
2. **API Tests** - Live GitHub API tests for integration scenarios  
3. **Integration Tests** - End-to-end tests with real services

## Test Structure

```
tests/
├── unit/                    # Unit tests with mocks
│   └── test_github_pr_manager.py
├── api/                     # Live API tests
│   ├── test_focused_search.py
│   └── test_simplified_api.py
├── integration/             # Integration tests
│   └── integration_test.py
├── storage/                 # Storage layer tests
├── runners/                 # Runner component tests
└── pr_managers/            # PR manager tests
```

## Writing Unit Tests

### Best Practices

1. **Use Mocks**: Mock external dependencies (GitHub API, AWS services)
2. **Test Edge Cases**: Cover error conditions and boundary cases
3. **Follow AAA Pattern**: Arrange, Act, Assert
4. **Use Descriptive Names**: Test method names should describe the scenario

### Example Unit Test

```python
import pytest
from unittest.mock import Mock, patch
from src.pr_managers.github import GitHubPRCommentManager

class TestGitHubPRCommentManager:
    
    @pytest.fixture
    def manager(self):
        """Create a GitHubPRCommentManager instance for testing"""
        with patch.dict('os.environ', {'IAC_CI_GITHUB_TOKEN': 'test_token'}):
            return GitHubPRCommentManager()
    
    @pytest.fixture
    def mock_response(self):
        """Create a mock response object"""
        response = Mock()
        response.status_code = 200
        response.json.return_value = {"id": 12345, "status": True}
        return response
    
    def test_search_comments_found(self, manager, mock_response):
        """Test search_comments when comments are found"""
        mock_response.json.return_value = [
            {"id": 123, "body": "Some comment\n\n###test### #tag1 #tag2"},
            {"id": 456, "body": "Another comment\n\n###other### #tag3"}
        ]
        
        with patch.object(manager, '_make_request_with_retry', return_value=mock_response):
            result = manager.search_comments("owner/repo", 1, "test")
            
        assert result == [123]
```

### What Unit Tests Cover

- **Initialization**: Token handling, default repository setup
- **URL Construction**: Proper GitHub API endpoint building
- **Search Logic**: Tag parsing and matching at last line only
- **Error Handling**: HTTP error responses, rate limiting
- **CRUD Operations**: Create, read, update, delete operations
- **Tag Management**: Tag formatting, parsing, and validation

## Writing API Tests

### Best Practices

1. **Use Real API**: Test against actual GitHub API
2. **Isolate Test Data**: Use unique identifiers to avoid conflicts
3. **Clean Up**: Remove test artifacts when possible
4. **Handle Rate Limits**: Include delays for API rate limits

### Example API Test

```python
#!/usr/bin/env python3
"""
Test the focused search_comments behavior - last line only
"""

import os
import sys
import time
sys.path.insert(0, '/app/src')

from pr_managers.github import GitHubPRCommentManager

def test_focused_search():
    """Test that search_comments only looks at last line"""
    
    try:
        github_token = os.getenv("IAC_CI_GITHUB_TOKEN")
        if not github_token:
            print("❌ IAC_CI_GITHUB_TOKEN not found in environment")
            return False
            
        manager = GitHubPRCommentManager(token=github_token, repo_name="williaumwu/test-pr-comments")
        pr_number = 1
        
        # Test 1: Create comment with tags at last line (should be found)
        unique_search = f"test-lastline-{int(time.time())}"
        body = "This is a test comment.\nSome details here.\nMore info."
        tags = ["production", "aws"]
        full_body = f"{body}\n\n{manager.format_tags(unique_search, tags)}"
        
        result = manager.create_comment(manager.default_repo, pr_number, full_body)
        if not result['status']:
            print("❌ Failed to create comment")
            return False
        
        # Test 2: Search should find it (tags at last line)
        found_comments = manager.search_comments(manager.default_repo, pr_number, unique_search)
        if found_comments:
            print(f"✅ Found {len(found_comments)} comments with '{unique_search}' at last line")
        else:
            print("❌ Should have found comment with tags at last line")
            return False
        
        return True
        
    except Exception as e:
        print(f"❌ Test failed: {e}")
        return False
```

### What API Tests Cover

- **Real API Integration**: Actual GitHub API calls
- **Authentication**: Token-based authentication
- **Search Behavior**: Last-line-only tag searching
- **Comment Lifecycle**: Create, search, update operations
- **Rate Limiting**: Handling of API rate limits
- **Error Scenarios**: Network issues, permission problems

## Writing Integration Tests

### Best Practices

1. **Test Real Scenarios**: Use actual repositories and PRs
2. **Environment Setup**: Ensure proper credentials and configuration
3. **Comprehensive Workflows**: Test complete user journeys
4. **Monitoring**: Include logging and status reporting

### Example Integration Test

```python
#!/usr/bin/env python3
"""
Integration test for GitHubPRCommentManager with real GitHub API
"""

import os
import sys
import pytest
sys.path.insert(0, '/app/src')

from src.pr_managers.github import GitHubPRCommentManager

def test_real_github_api():
    """Test the GitHubPRCommentManager with real GitHub API"""
    
    # Initialize the manager (will use IAC_CI_GITHUB_TOKEN from environment)
    manager = GitHubPRCommentManager()
    print("✅ GitHubPRCommentManager initialized successfully")
    
    # Test search_comments on a real PR
    pr_number = 1
    print(f"🔍 Testing search_comments on octocat/Hello-World#{pr_number}")
    
    comment_ids = manager.search_comments("octocat/Hello-World", pr_number, "test")
    print(f"✅ search_comments returned: {comment_ids}")
    
    # Test URL construction
    url = manager._construct_url("octocat", "Hello-World", pr_number, "comments")
    expected = "https://api.github.com/repos/octocat/Hello-World/issues/1/comments"
    
    if url == expected:
        print("✅ URL construction test passed")
    else:
        print(f"❌ URL construction failed: got {url}, expected {expected}")
        pytest.fail("URL construction failed")
```

### What Integration Tests Cover

- **End-to-End Workflows**: Complete user scenarios
- **Real Service Integration**: Actual GitHub repositories
- **Configuration Management**: Environment variable handling
- **Error Recovery**: Handling of real-world failures
- **Performance**: Response times and throughput

## Focused Search Functionality

### Tag Format

The system uses a specific tag format for comment identification:

```
###search_string### #tag1 #tag2 #tag3
```

### Search Behavior

1. **Last Line Only**: Only searches the last non-empty line of comments
2. **Exact Match**: Requires exact `###search_string###` match
3. **Tag Filtering**: Optional tag matching with AND logic
4. **Case Sensitive**: Search strings are case sensitive

### Test Scenarios for Focused Search

1. **Tags at Last Line**: Should be found
2. **Tags in Middle**: Should NOT be found
3. **Multiple Tags**: All required tags must be present
4. **No Tags**: Only search string matching
5. **Empty Comments**: Should return empty results

## Running Tests

### Docker Test Environment

```bash
# Source credentials and run tests
source /tmp/.credentials/aws/iam-test-user-2a.txt
source /tmp/.credentials/github/williamwu/config0-tf-pull-pr.token.env
sudo docker run --rm -e AWS_ACCESS_KEY_ID -e AWS_SECRET_ACCESS_KEY -e AWS_DEFAULT_REGION -e IAC_CI_GITHUB_TOKEN -e GITHUB_TOKEN iac-ci-test ./scripts/run-unit-tests.sh
```

### Local Test Execution

```bash
# Run unit tests only
python -m pytest tests/unit/ -v --tb=short --cov=src --cov-report=term-missing

# Run API tests
python -m pytest tests/api/ -v

# Run integration tests
python -m pytest tests/integration/ -v

# Run all tests
./scripts/run-all-tests.sh
```

## Test Coverage

### Current Coverage Areas

- **PR Comment Management**: 99% coverage for storage classes
- **GitHub API Integration**: Comprehensive unit and API test coverage
- **Tag Management**: Full coverage of tag parsing and formatting
- **Error Handling**: HTTP errors, rate limiting, authentication
- **Storage Layer**: S3, Lambda, and temporary storage testing

### Coverage Reports

Tests generate coverage reports showing:
- Statement coverage percentage
- Missing lines for each file
- Overall project coverage

## Test Data Management

### Unique Identifiers

Use timestamps and UUIDs for unique test data:

```python
import time
import uuid

unique_search = f"test-{int(time.time())}-{uuid.uuid4()[:8]}"
```

### Test Repositories

- **Unit Tests**: Mocked responses, no real data needed
- **API Tests**: `williaumwu/test-pr-comments` for controlled testing
- **Integration Tests**: Public repositories like `octocat/Hello-World`

## Environment Configuration

### Required Environment Variables

- `IAC_CI_GITHUB_TOKEN`: GitHub personal access token
- `GITHUB_TOKEN`: Alternative GitHub token
- `AWS_ACCESS_KEY_ID`: AWS access key (for storage tests)
- `AWS_SECRET_ACCESS_KEY`: AWS secret key
- `AWS_DEFAULT_REGION`: AWS region

### Docker Configuration

The test Docker image includes:
- Python 3.11 runtime
- Required dependencies from requirements.txt
- AWS CLI for storage tests
- Test scripts and configuration

## Debugging Tests

### Common Issues

1. **Rate Limiting**: GitHub API rate limits
2. **Authentication**: Missing or invalid tokens
3. **Network**: Connectivity issues
4. **Permissions**: Insufficient repository access

### Debugging Techniques

1. **Verbose Output**: Use `-vv` flag for detailed pytest output
2. **Logging**: Add print statements for debugging
3. **Mock Inspection**: Check mock call counts and arguments
4. **API Response**: Log actual API responses for troubleshooting

## Best Practices Summary

1. **Isolate Tests**: Each test should be independent
2. **Use Fixtures**: Reusable test setup with pytest fixtures
3. **Mock External Services**: Avoid dependencies on external services in unit tests
4. **Clean Test Data**: Remove or use unique test data
5. **Handle Errors Gracefully**: Proper error handling and cleanup
6. **Document Tests**: Clear test descriptions and comments
7. **Maintain Coverage**: Keep test coverage high for critical components
