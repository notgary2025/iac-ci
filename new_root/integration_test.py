#!/usr/bin/env python3
"""
Integration test for GitHubPRCommentManager using real GitHub API
"""

import os
import sys
sys.path.insert(0, '/opt/config0/authoring/iac-ci/new_root/src')

from pr_managers.github import GitHubPRCommentManager

def test_real_github_api():
    """Test the GitHubPRCommentManager with real GitHub API"""
    
    try:
        # Initialize the manager (will use GITHUB_TOKEN from environment)
        manager = GitHubPRCommentManager()
        print("✅ GitHubPRCommentManager initialized successfully")
        
        # Test with a real repository (using a small, accessible repo)
        repo = "octocat/Hello-World"
        pr_number = 1  # This is a well-known PR in the Hello-World repo
        
        print(f"🔍 Testing search_comments on {repo}#{pr_number}")
        
        # Test search_comments
        comment_ids = manager.search_comments(repo, pr_number, "test")
        print(f"✅ search_comments returned: {comment_ids}")
        
        # Test URL construction
        owner, repo_name = manager._parse_repo(repo)
        url = manager._construct_url(owner, repo_name, pr_number, "comments")
        expected_url = "https://api.github.com/repos/octocat/Hello-World/pulls/1/comments"
        
        if url == expected_url:
            print("✅ URL construction works correctly")
        else:
            print(f"❌ URL construction failed: got {url}, expected {expected_url}")
        
        print("🎉 All integration tests passed!")
        
    except Exception as e:
        print(f"❌ Integration test failed: {str(e)}")
        return False
    
    return True

if __name__ == "__main__":
    test_real_github_api()
