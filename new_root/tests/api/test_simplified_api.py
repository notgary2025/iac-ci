#!/usr/bin/env python3
"""
Test the simplified tag management API with real GitHub API
"""

import os
import sys
import time
sys.path.insert(0, '/app/src')

from pr_managers.github import GitHubPRCommentManager

def test_simplified_api():
    """Test the simplified API"""
    
    try:
        github_token = os.getenv("IAC_CI_GITHUB_TOKEN")
        if not github_token:
            print("❌ IAC_CI_GITHUB_TOKEN not found in environment")
            return False
            
        # Initialize with default repo
        manager = GitHubPRCommentManager(token=github_token, repo_name="williaumwu/test-pr-comments")
        pr_number = 1
        
        print(f"🏷️ Testing simplified API on {manager.default_repo}#{pr_number}")
        
        # Test 1: Create comment with tags
        print("📝 Test 1: Create comment with tags...")
        body = "This is a deployment comment."
        tags = ["production", "aws", "ec2"]
        result = manager.create_comment(manager.default_repo, pr_number, f"{body}\n\n{manager.format_tags('deployment', tags)}")
        
        if not result['status']:
            print("❌ Failed to create comment")
            return False
            
        comment_id = result['id']
        print(f"✅ Created comment ID: {comment_id}")
        
        # Test 2: Search comments with tags
        print("📝 Test 2: Search comments with tags...")
        comment_ids = manager.search_comments(manager.default_repo, pr_number, "deployment", ["production", "aws"])
        
        if comment_ids:
            print(f"✅ Found {len(comment_ids)} matching comments")
        else:
            print("❌ No matching comments found")
            return False
        
        # Test 3: Upsert comment (should update existing)
        print("📝 Test 3: Upsert comment (update existing)...")
        new_body = "Updated deployment information."
        new_tags = ["production", "aws", "ec2", "monitoring"]
        result = manager.upsert_comment(manager.default_repo, pr_number, "deployment", new_body, new_tags)
        
        if result['status'] and result['action'] == 'updated':
            print(f"✅ Updated comment ID: {result['id']}")
        else:
            print("❌ Failed to upsert comment")
            return False
        
        # Test 4: Upsert comment with new search string (should create new)
        print("📝 Test 4: Upsert comment (create new)...")
        unique_search = f"test-{int(time.time())}"
        result = manager.upsert_comment(manager.default_repo, pr_number, unique_search, "Security scan results.", ["security", "owasp"])
        
        if result['status'] and result['action'] == 'created':
            print(f"✅ Created new comment ID: {result['id']}")
        else:
            print("❌ Failed to create new comment")
            return False
        
        # Test 5: Search without tags
        print("📝 Test 5: Search without tags...")
        comment_ids = manager.search_comments(manager.default_repo, pr_number, "deployment")
        
        if comment_ids:
            print(f"✅ Found {len(comment_ids)} comments with 'deployment'")
        else:
            print("❌ No comments found with 'deployment'")
            return False
        
        print("🎉 All simplified API tests passed!")
        return True
        
    except Exception as e:
        print(f"❌ Test failed: {e}")
        return False

if __name__ == "__main__":
    test_simplified_api()
