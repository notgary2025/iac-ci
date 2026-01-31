#!/usr/bin/env python3
"""
Test delete_comment functionality
"""

import os
import sys
sys.path.insert(0, '/opt/config0/authoring/iac-ci/new_root/src')

from pr_managers.github import GitHubPRCommentManager

def test_delete_comment():
    """Test delete_comment functionality"""
    
    try:
        manager = GitHubPRCommentManager()
        repo = "williaumwu/test-pr-comments"
        pr_number = 1
        
        print(f"🗑️ Testing delete_comment on {repo}#{pr_number}")
        
        # First create a comment to delete
        print("📝 Creating comment to delete...")
        create_result = manager.create_comment(
            repo, 
            pr_number, 
            "🗑️ **DELETE TEST** - This comment will be deleted\n\n"
            "⏳ This comment is marked for deletion\n"
            f"🕐 Created: {os.popen('date').read().strip()}"
        )
        
        comment_id = create_result['id']
        print(f"✅ Created comment {comment_id} for deletion test")
        
        # Now delete the comment
        print("🗑️ Deleting the comment...")
        delete_success = manager.delete_comment(repo, comment_id)
        
        if delete_success:
            print(f"✅ Comment {comment_id} deleted successfully!")
        else:
            print(f"❌ Failed to delete comment {comment_id}")
            return False
        
        # Create and delete another comment to test multiple deletions
        print("📝 Creating second comment to delete...")
        create_result2 = manager.create_comment(
            repo, 
            pr_number, 
            "🗑️ **SECOND DELETE TEST** - Another comment for deletion\n\n"
            "🔄 Testing multiple delete operations"
        )
        
        comment_id2 = create_result2['id']
        print(f"✅ Created second comment {comment_id2}")
        
        print("🗑️ Deleting second comment...")
        delete_success2 = manager.delete_comment(repo, comment_id2)
        
        if delete_success2:
            print(f"✅ Second comment {comment_id2} deleted successfully!")
        else:
            print(f"❌ Failed to delete second comment {comment_id2}")
            return False
        
        print("🎉 delete_comment tests passed!")
        return True
        
    except Exception as e:
        print(f"❌ delete_comment test failed: {str(e)}")
        return False

if __name__ == "__main__":
    test_delete_comment()
