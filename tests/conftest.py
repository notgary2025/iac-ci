"""
Shared fixtures and configuration for PR Comment Manager tests

This module provides common test fixtures and configuration that can be used
across all test modules in the pr_managers test suite.
"""

import pytest
import os
from unittest.mock import patch


@pytest.fixture(scope="session")
def test_config():
    """
    Load test configuration from .instructions.yaml or provide defaults.
    
    Returns:
        dict: Test configuration including repo, PR numbers, and token file paths
    """
    # Default test configuration based on specifications
    config = {
        "github": {
            "repo": "williaumwu/test-pr-comments",
            "test_pr_number": 1,
            "token_env_file": "/tmp/.credentials/github/williamwu/config0-tf-pull-pr.token.env"
        },
        "gitlab": {
            "repo": "test-group/test-project",
            "test_pr_number": 1,
            "token_env_file": "/tmp/.credentials/gitlab/test.token.env"
        },
        "bitbucket": {
            "repo": "test-workspace/test-repo", 
            "test_pr_number": 1,
            "token_env_file": "/tmp/.credentials/bitbucket/test.token.env"
        }
    }
    
    # Try to load from environment variables if available
    if os.getenv("TEST_GITHUB_REPO"):
        config["github"]["repo"] = os.getenv("TEST_GITHUB_REPO")
    if os.getenv("TEST_GITHUB_PR_NUMBER"):
        config["github"]["test_pr_number"] = int(os.getenv("TEST_GITHUB_PR_NUMBER"))
    
    return config


@pytest.fixture
def mock_github_token():
    """
    Provide a mock GitHub token for testing.
    
    Returns:
        str: Mock GitHub token
    """
    return "mock_github_token_12345"


@pytest.fixture
def mock_env_vars(mock_github_token):
    """
    Set up mock environment variables for testing.
    
    Args:
        mock_github_token (str): Mock GitHub token
        
    Yields:
        None: Context manager with mocked environment
    """
    env_vars = {
        "GITHUB_TOKEN": mock_github_token,
        "GITLAB_TOKEN": "mock_gitlab_token_12345",
        "BITBUCKET_TOKEN": "mock_bitbucket_token_12345"
    }
    
    with patch.dict('os.environ', env_vars, clear=True):
        yield env_vars


@pytest.fixture
def sample_comments_data():
    """
    Provide sample comment data for testing.
    
    Returns:
        dict: Sample comment data in various formats
    """
    return {
        "github_comments": [
            {
                "id": 123,
                "body": "This is a test comment with search_string",
                "user": {"login": "testuser"}
            },
            {
                "id": 456, 
                "body": "Another comment without the search term",
                "user": {"login": "anotheruser"}
            },
            {
                "id": 789,
                "body": "search_string found here too",
                "user": {"login": "thirduser"}
            }
        ],
        "empty_comments": [],
        "single_comment": [
            {
                "id": 999,
                "body": "A single comment",
                "user": {"login": "singleuser"}
            }
        ]
    }


@pytest.fixture
def sample_api_responses():
    """
    Provide sample API response data for testing.
    
    Returns:
        dict: Sample API response data
    """
    return {
        "github": {
            "create_success": {
                "id": 12345,
                "url": "https://github.com/owner/repo/pull/1#issuecomment-12345"
            },
            "update_success": {
                "id": 12345,
                "body": "Updated comment body"
            },
            "delete_success": None  # 204 No Content
        }
    }


@pytest.fixture
def error_scenarios():
    """
    Provide error scenario data for testing.
    
    Returns:
        dict: Error scenarios with status codes and messages
    """
    return {
        "not_found": {
            "status_code": 404,
            "message": "Not Found",
            "description": "Resource not found"
        },
        "unauthorized": {
            "status_code": 401,
            "message": "Unauthorized", 
            "description": "Authentication failed"
        },
        "forbidden": {
            "status_code": 403,
            "message": "Forbidden",
            "description": "Access denied"
        },
        "rate_limit": {
            "status_code": 403,
            "message": "API rate limit exceeded",
            "description": "Rate limiting triggered"
        },
        "validation_error": {
            "status_code": 422,
            "message": "Validation Failed",
            "description": "Invalid request data"
        },
        "server_error": {
            "status_code": 500,
            "message": "Internal Server Error",
            "description": "Server error occurred"
        }
    }


class MockResponse:
    """
    Mock HTTP response class for testing.
    
    This class simulates HTTP responses for testing purposes.
    """
    
    def __init__(self, status_code=200, json_data=None, text=""):
        """
        Initialize mock response.
        
        Args:
            status_code (int): HTTP status code
            json_data (dict): JSON response data
            text (str): Response text
        """
        self.status_code = status_code
        self.json_data = json_data or {}
        self.text = text
    
    def json(self):
        """Return JSON data."""
        return self.json_data


@pytest.fixture
def mock_response_factory():
    """
    Factory for creating mock responses.
    
    Returns:
        callable: Function that creates MockResponse instances
    """
    def create_mock_response(status_code=200, json_data=None, text=""):
        return MockResponse(status_code, json_data, text)
    
    return create_mock_response


# Pytest configuration and markers
def pytest_configure(config):
    """
    Configure pytest with custom markers.
    
    Args:
        config: Pytest config object
    """
    config.addinivalue_line(
        "markers", "github: Tests for GitHub PR comment manager"
    )
    config.addinivalue_line(
        "markers", "gitlab: Tests for GitLab PR comment manager"
    )
    config.addinivalue_line(
        "markers", "bitbucket: Tests for Bitbucket PR comment manager"
    )
    config.addinivalue_line(
        "markers", "integration: Integration tests that require real API access"
    )
    config.addinivalue_line(
        "markers", "unit: Unit tests that use mocks"
    )


# Custom pytest collection hook to skip integration tests unless explicitly enabled
def pytest_collection_modifyitems(config, items):
    """
    Modify test collection to skip integration tests by default.
    
    Args:
        config: Pytest config object
        items: List of test items
    """
    if not config.getoption("--integration"):
        skip_integration = pytest.mark.skip(reason="need --integration option to run")
        for item in items:
            if "integration" in item.keywords:
                item.add_marker(skip_integration)


def pytest_addoption(parser):
    """
    Add custom command line options to pytest.
    
    Args:
        parser: Pytest argument parser
    """
    parser.addoption(
        "--integration",
        action="store_true",
        default=False,
        help="run integration tests that require real API access"
    )
