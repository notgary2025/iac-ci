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
    
    # This should work even without exact matches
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
    
    print("🎉 All integration tests passed!")

if __name__ == "__main__":
    test_real_github_api()
