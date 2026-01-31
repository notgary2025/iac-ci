#!/usr/bin/env python3
"""
Test create_comment functionality
"""

import os
import sys
sys.path.insert(0, '/opt/config0/authoring/iac-ci/new_root/src')

from pr_managers.github import GitHubPRCommentManager

def test_create_comment():
    """Test create_comment functionality"""
    
    try:
        manager = GitHubPRCommentManager()
        repo = "williaumwu/test-pr-comments"
        pr_number = 1
        
        print(f"📝 Testing create_comment on {repo}#{pr_number}")
        
        # Create a test comment
        result = manager.create_comment(
            repo, 
            pr_number, 
            "🧪 **CREATE TEST** - This comment tests the create_comment functionality\n\n"
            "✅ Created by GitHubPRCommentManager\n"
            f"🕐 Timestamp: {os.popen('date').read().strip()}"
        )
        
        print(f"✅ Comment created successfully!")
        print(f"   Comment ID: {result['id']}")
        print(f"   Status: {result['status']}")
        
        # Create another comment with different content
        result2 = manager.create_comment(
            repo, 
            pr_number, 
            "🚀 **SECOND TEST** - Another test comment to verify multiple creates work\n\n"
            "🔧 Testing create_comment reliability"
        )
        
        print(f"✅ Second comment created!")
        print(f"   Comment ID: {result2['id']}")
        print(f"   Status: {result2['status']}")
        
        print("🎉 create_comment tests passed!")
        return True
        
    except Exception as e:
        print(f"❌ create_comment test failed: {str(e)}")
        return False

if __name__ == "__main__":
    test_create_comment()
