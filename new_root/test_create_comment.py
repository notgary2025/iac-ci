#!/usr/bin/env python3
"""
Test creating a real comment with GitHubPRCommentManager
"""

import os
import sys
sys.path.insert(0, '/opt/config0/authoring/iac-ci/new_root/src')

from pr_managers.github import GitHubPRCommentManager

def test_create_comment():
    """Test creating a real comment"""
    
    try:
        manager = GitHubPRCommentManager()
        
        # Test on the correct repository from .instructions.yaml
        repo = "williaumwu/test-pr-comments" 
        pr_number = 1
        
        print(f"📝 Creating comment on {repo}#{pr_number}")
        
        result = manager.create_comment(
            repo, 
            pr_number, 
            "🧪 Test comment from GitHubPRCommentManager implementation\n\nThis proves the ABC PR Managers system works with real GitHub API! ✅"
        )
        
        print(f"✅ Comment created successfully!")
        print(f"   Comment ID: {result['id']}")
        print(f"   Status: {result['status']}")
        
        return result['id']
        
    except Exception as e:
        print(f"❌ Failed to create comment: {str(e)}")
        return None

if __name__ == "__main__":
    comment_id = test_create_comment()
    if comment_id:
        print(f"\n🎉 SUCCESS! Comment ID {comment_id} was created.")
        print("The GitHubPRCommentManager implementation is working correctly!")
