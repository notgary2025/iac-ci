#!/usr/bin/env python3
"""
Integration tests for GitHubPRCommentManager with real GitHub API.

These tests require a valid GitHub token and make real API calls.
Run with: pytest tests/integration/integration_test.py -v --integration
"""

import os
import pytest

from src.pr_managers.github import GitHubPRCommentManager


@pytest.mark.integration
class TestGitHubIntegration:
    """Integration tests for GitHubPRCommentManager with real API."""
    
    @pytest.fixture(scope="class")
    def manager(self):
        """Create GitHubPRCommentManager for testing."""
        github_token = os.getenv("IAC_CI_GITHUB_TOKEN") or os.getenv("GITHUB_TOKEN")
        if not github_token:
            pytest.skip("GitHub token not available (IAC_CI_GITHUB_TOKEN or GITHUB_TOKEN)")
        
        return GitHubPRCommentManager(token=github_token)
    
    def test_manager_initialization(self, manager):
        """Test that manager initializes correctly."""
        assert manager is not None, "Manager should be initialized"
        assert manager.token is not None, "Manager should have token"
        assert manager.headers is not None, "Manager should have headers"
    
    def test_search_comments_on_public_repo(self, manager):
        """Test search_comments on a public repository."""
        # octocat/Hello-World is a public test repo
        pr_number = 1
        
        # This should work even without exact matches (returns empty list)
        comment_ids = manager.search_comments("octocat/Hello-World", pr_number, "nonexistent-search")
        
        assert isinstance(comment_ids, list), "Should return a list"
    
    def test_url_construction(self, manager):
        """Test URL construction for different endpoints."""
        # Comments endpoint (uses issues API)
        url = manager._construct_url("octocat", "Hello-World", 1, "comments")
        expected = "https://api.github.com/repos/octocat/Hello-World/issues/1/comments"
        assert url == expected, f"URL construction failed: got {url}"
        
        # Other endpoints (uses pulls API)
        url2 = manager._construct_url("octocat", "Hello-World", 1, "reviews")
        expected2 = "https://api.github.com/repos/octocat/Hello-World/pulls/1/reviews"
        assert url2 == expected2, f"URL construction failed for reviews: got {url2}"
    
    def test_parse_repo(self, manager):
        """Test repository parsing."""
        owner, repo = manager._parse_repo("octocat/Hello-World")
        
        assert owner == "octocat", "Owner should be octocat"
        assert repo == "Hello-World", "Repo should be Hello-World"
    
    def test_parse_repo_invalid(self, manager):
        """Test that invalid repo format raises error."""
        with pytest.raises(ValueError, match="Repository must be in format"):
            manager._parse_repo("invalid-format")
