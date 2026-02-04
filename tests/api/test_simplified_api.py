#!/usr/bin/env python3
"""
Integration tests for simplified tag management API with real GitHub API.

These tests require a valid GitHub token and make real API calls.
Run with: pytest tests/api/test_simplified_api.py -v --integration
"""

import os
import time
import pytest

from src.pr_managers.github import GitHubPRCommentManager


@pytest.mark.integration
class TestSimplifiedAPI:
    """Test the simplified tag management API with real GitHub."""
    
    @pytest.fixture(scope="class")
    def manager(self):
        """Create GitHubPRCommentManager for testing."""
        github_token = os.getenv("IAC_CI_GITHUB_TOKEN") or os.getenv("GITHUB_TOKEN")
        if not github_token:
            pytest.skip("GitHub token not available (IAC_CI_GITHUB_TOKEN or GITHUB_TOKEN)")
        
        repo = os.getenv("TEST_GITHUB_REPO", "williaumwu/test-pr-comments")
        return GitHubPRCommentManager(token=github_token, repo_name=repo)
    
    @pytest.fixture(scope="class")
    def pr_number(self):
        """Get PR number for testing."""
        return int(os.getenv("TEST_GITHUB_PR_NUMBER", "1"))
    
    def test_create_comment_with_tags(self, manager, pr_number):
        """Test creating a comment with tags."""
        unique_search = f"test-create-{int(time.time())}"
        body = "This is a deployment comment."
        tags = ["production", "aws", "ec2"]
        full_body = f"{body}\n\n{manager.format_tags(unique_search, tags)}"
        
        result = manager.create_comment(manager.default_repo, pr_number, full_body)
        
        assert result['status'], "Failed to create comment"
        assert 'id' in result, "Result should contain comment ID"
        assert result['id'] > 0, "Comment ID should be positive"
    
    def test_search_comments_with_tags(self, manager, pr_number):
        """Test searching comments with specific tags."""
        unique_search = f"test-search-{int(time.time())}"
        body = "Searchable comment."
        tags = ["searchable", "test"]
        full_body = f"{body}\n\n{manager.format_tags(unique_search, tags)}"
        
        # Create the comment first
        result = manager.create_comment(manager.default_repo, pr_number, full_body)
        assert result['status'], "Failed to create comment for search test"
        
        # Search with matching tags
        found = manager.search_comments(manager.default_repo, pr_number, unique_search, ["searchable"])
        assert found, "Should find comment with 'searchable' tag"
        assert result['id'] in found, "Created comment should be in search results"
    
    def test_search_comments_without_tags(self, manager, pr_number):
        """Test searching comments without specifying tags."""
        unique_search = f"test-notags-{int(time.time())}"
        body = "Comment for no-tag search."
        tags = ["notags", "test"]
        full_body = f"{body}\n\n{manager.format_tags(unique_search, tags)}"
        
        # Create the comment
        result = manager.create_comment(manager.default_repo, pr_number, full_body)
        assert result['status'], "Failed to create comment"
        
        # Search without tags (should find by search string only)
        found = manager.search_comments(manager.default_repo, pr_number, unique_search)
        assert found, "Should find comment by search string only"
    
    def test_upsert_creates_new_comment(self, manager, pr_number):
        """Test that upsert creates a new comment when none exists."""
        unique_search = f"test-upsert-new-{int(time.time())}"
        body = "New comment via upsert."
        tags = ["upsert", "new"]
        
        result = manager.upsert_comment(manager.default_repo, pr_number, unique_search, body, tags)
        
        assert result['status'], "Upsert should succeed"
        assert result['action'] == 'created', "Should create new comment"
        assert 'id' in result, "Result should contain comment ID"
    
    def test_upsert_updates_existing_comment(self, manager, pr_number):
        """Test that upsert updates an existing comment."""
        unique_search = f"test-upsert-update-{int(time.time())}"
        
        # First create
        body1 = "Original comment."
        tags1 = ["original"]
        result1 = manager.upsert_comment(manager.default_repo, pr_number, unique_search, body1, tags1)
        assert result1['status'], "First upsert should succeed"
        assert result1['action'] == 'created', "First upsert should create"
        
        original_id = result1['id']
        
        # Then update
        body2 = "Updated comment."
        tags2 = ["updated"]
        result2 = manager.upsert_comment(manager.default_repo, pr_number, unique_search, body2, tags2)
        
        assert result2['status'], "Second upsert should succeed"
        assert result2['action'] == 'updated', "Second upsert should update"
        assert result2['id'] == original_id, "Should update same comment"
    
    def test_format_tags(self, manager):
        """Test the format_tags helper method."""
        result = manager.format_tags("deployment", ["prod", "aws"])
        
        assert "###deployment###" in result, "Should contain search string"
        assert "#prod" in result, "Should contain prod tag"
        assert "#aws" in result, "Should contain aws tag"
