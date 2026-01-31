#!/usr/bin/env python3
"""
Test update_comment functionality
"""

import os
import sys
sys.path.insert(0, '/opt/config0/authoring/iac-ci/new_root/src')

from pr_managers.github import GitHubPRCommentManager

def test_update_comment():
    """Test update_comment functionality"""
    
    try:
        manager = GitHubPRCommentManager()
        repo = "williaumwu/test-pr-comments"
        pr_number = 1
        
        print(f"✏️ Testing update_comment on {repo}#{pr_number}")
        
        # First create a comment to update
        print("📝 Creating comment to update...")
        create_result = manager.create_comment(
            repo, 
            pr_number, 
            "🔄 **UPDATE TEST** - This comment will be updated\n\n"
            "⏳ Original content - will be modified"
        )
        
        comment_id = create_result['id']
        print(f"✅ Created comment {comment_id} for update test")
        
        # Now update the comment
        print("✏️ Updating the comment...")
        update_success = manager.update_comment(
            repo,
            comment_id,
            "🔄 **UPDATED!** - This comment has been successfully updated\n\n"
            f"✅ Updated comment ID: {comment_id}\n"
            f"🕐 Update timestamp: {os.popen('date').read().strip()}\n"
            "🎯 GitHubPRCommentManager update_comment functionality working!"
        )
        
        if update_success:
            print(f"✅ Comment {comment_id} updated successfully!")
        else:
            print(f"❌ Failed to update comment {comment_id}")
            return False
        
        # Update it again to test multiple updates
        print("✏️ Updating the comment again...")
        update_success2 = manager.update_comment(
            repo,
            comment_id,
            "🔄 **DOUBLE UPDATED!** - This comment has been updated twice\n\n"
            f"🔄 Second update of comment ID: {comment_id}\n"
            f"🕐 Final update: {os.popen('date').read().strip()}\n"
            "🚀 Multiple updates working perfectly!"
        )
        
        if update_success2:
            print(f"✅ Comment {comment_id} updated second time successfully!")
        else:
            print(f"❌ Failed second update of comment {comment_id}")
            return False
        
        print("🎉 update_comment tests passed!")
        return True
        
    except Exception as e:
        print(f"❌ update_comment test failed: {str(e)}")
        return False

if __name__ == "__main__":
    test_update_comment()
