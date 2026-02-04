#!/usr/bin/env python3
"""
Integration tests for focused search_comments behavior - last line only.

These tests require a valid GitHub token and make real API calls.
Run with: pytest tests/api/test_focused_search.py -v --integration
"""

import os
import time
import pytest

from src.pr_managers.github import GitHubPRCommentManager


@pytest.mark.integration
class TestFocusedSearch:
    """Test that search_comments only looks at tag blocks on the last line."""
    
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
    
    def test_search_finds_tags_at_last_line(self, manager, pr_number):
        """Test that search_comments finds comments with tags at last line."""
        unique_search = f"test-lastline-{int(time.time())}"
        body = "This is a test comment.\nSome details here.\nMore info."
        tags = ["production", "aws"]
        full_body = f"{body}\n\n{manager.format_tags(unique_search, tags)}"
        
        # Create comment with tags at last line
        result = manager.create_comment(manager.default_repo, pr_number, full_body)
        assert result['status'], "Failed to create comment"
        
        comment_id = result['id']
        
        # Search should find it
        found_comments = manager.search_comments(manager.default_repo, pr_number, unique_search)
        assert found_comments, f"Should have found comment with tags at last line (search: {unique_search})"
        assert comment_id in found_comments, f"Comment {comment_id} should be in results"
    
    def test_search_with_specific_tags(self, manager, pr_number):
        """Test that search_comments finds comments with specific tags."""
        unique_search = f"test-tags-{int(time.time())}"
        body = "Deployment comment with specific tags."
        tags = ["production", "aws", "ec2"]
        full_body = f"{body}\n\n{manager.format_tags(unique_search, tags)}"
        
        # Create comment
        result = manager.create_comment(manager.default_repo, pr_number, full_body)
        assert result['status'], "Failed to create comment"
        
        # Search with matching tag
        found_with_tag = manager.search_comments(manager.default_repo, pr_number, unique_search, ["production"])
        assert found_with_tag, "Should find comment with 'production' tag"
        
        # Search with non-matching tag
        not_found = manager.search_comments(manager.default_repo, pr_number, unique_search, ["nonexistent"])
        assert not not_found, "Should NOT find comment with non-existent tag"
    
    def test_search_ignores_tags_not_at_last_line(self, manager, pr_number):
        """Test that search_comments ignores tags NOT at the last line."""
        unique_search = f"test-middle-{int(time.time())}"
        
        # Create comment with tags in the MIDDLE (not last line)
        body_with_tags_middle = f"Tags in middle:\n{manager.format_tags(unique_search, ['test'])}\n\nSome text after tags."
        
        result = manager.create_comment(manager.default_repo, pr_number, body_with_tags_middle)
        assert result['status'], "Failed to create comment with tags in middle"
        
        # Search should NOT find it (tags not at last line)
        not_found = manager.search_comments(manager.default_repo, pr_number, unique_search)
        assert not not_found, "Should NOT find comment with tags not at last line"
    
    def test_search_empty_results(self, manager, pr_number):
        """Test that search returns empty list for non-existent search string."""
        unique_search = f"nonexistent-{int(time.time())}"
        
        results = manager.search_comments(manager.default_repo, pr_number, unique_search)
        assert results == [], "Should return empty list for non-existent search string"
