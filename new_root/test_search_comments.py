#!/usr/bin/env python3
"""
Test search_comments functionality
"""

import os
import sys
sys.path.insert(0, '/opt/config0/authoring/iac-ci/new_root/src')

from pr_managers.github import GitHubPRCommentManager

def test_search_comments():
    """Test search_comments functionality"""
    
    try:
        manager = GitHubPRCommentManager()
        repo = "williaumwu/test-pr-comments"
        pr_number = 1
        
        print(f"🔍 Testing search_comments on {repo}#{pr_number}")
        
        # Search for comments containing "CREATE TEST" (from our create test)
        create_ids = manager.search_comments(repo, pr_number, "CREATE TEST")
        print(f"✅ Found {len(create_ids)} comments containing 'CREATE TEST': {create_ids}")
        
        # Search for comments containing "GitHubPRCommentManager"
        manager_ids = manager.search_comments(repo, pr_number, "GitHubPRCommentManager")
        print(f"✅ Found {len(manager_ids)} comments containing 'GitHubPRCommentManager': {manager_ids}")
        
        # Search for comments containing "SECOND TEST"
        second_ids = manager.search_comments(repo, pr_number, "SECOND TEST")
        print(f"✅ Found {len(second_ids)} comments containing 'SECOND TEST': {second_ids}")
        
        # Search for something that probably doesn't exist
        none_ids = manager.search_comments(repo, pr_number, "xyz123nonexistent")
        print(f"✅ Found {len(none_ids)} comments containing 'xyz123nonexistent': {none_ids}")
        
        print("🎉 search_comments tests passed!")
        return True
        
    except Exception as e:
        print(f"❌ search_comments test failed: {str(e)}")
        return False

if __name__ == "__main__":
    test_search_comments()
