#!/usr/bin/env python3
"""
Test the focused search_comments behavior - last line only
"""

import os
import sys
import time
sys.path.insert(0, '/app/src')

from pr_managers.github import GitHubPRCommentManager

def test_focused_search():
    """Test that search_comments only looks at last line"""
    
    try:
        github_token = os.getenv("IAC_CI_GITHUB_TOKEN")
        if not github_token:
            print("❌ IAC_CI_GITHUB_TOKEN not found in environment")
            return False
            
        manager = GitHubPRCommentManager(token=github_token, repo_name="williaumwu/test-pr-comments")
        pr_number = 1
        
        print(f"🎯 Testing focused search on {manager.default_repo}#{pr_number}")
        
        # Test 1: Create comment with tags at last line (should be found)
        print("📝 Test 1: Create comment with tags at last line...")
        unique_search = f"test-lastline-{int(time.time())}"
        body = "This is a test comment.\nSome details here.\nMore info."
        tags = ["production", "aws"]
        full_body = f"{body}\n\n{manager.format_tags(unique_search, tags)}"
        
        result = manager.create_comment(manager.default_repo, pr_number, full_body)
        if not result['status']:
            print("❌ Failed to create comment")
            return False
        
        comment_id = result['id']
        print(f"✅ Created comment ID: {comment_id}")
        
        # Test 2: Search should find it (tags at last line)
        print("📝 Test 2: Search should find comment (tags at last line)...")
        found_comments = manager.search_comments(manager.default_repo, pr_number, unique_search)
        if found_comments:
            print(f"✅ Found {len(found_comments)} comments with '{unique_search}' at last line")
        else:
            print("❌ Should have found comment with tags at last line")
            return False
        
        # Test 3: Search with specific tags should find it
        print("📝 Test 3: Search with specific tags...")
        found_with_tags = manager.search_comments(manager.default_repo, pr_number, unique_search, ["production"])
        if found_with_tags:
            print(f"✅ Found {len(found_with_tags)} comments with '{unique_search}' + 'production' tag")
        else:
            print("❌ Should have found comment with production tag")
            return False
        
        # Test 4: Create comment with tags NOT at last line (should NOT be found)
        print("📝 Test 4: Create comment with tags NOT at last line...")
        unique_search2 = f"test-middle-{int(time.time())}"
        body_with_tags_middle = f"Tags in middle:\n{manager.format_tags(unique_search2, ['test'])}\n\nSome text after tags."
        
        result2 = manager.create_comment(manager.default_repo, pr_number, body_with_tags_middle)
        if not result2['status']:
            print("❌ Failed to create comment with tags in middle")
            return False
        
        comment_id2 = result2['id']
        print(f"✅ Created comment ID: {comment_id2} with tags in middle")
        
        # Test 5: Search should NOT find it (tags not at last line)
        print("📝 Test 5: Search should NOT find comment (tags not at last line)...")
        not_found_comments = manager.search_comments(manager.default_repo, pr_number, unique_search2)
        if not_found_comments:
            print(f"❌ Found {len(not_found_comments)} comments, but should NOT find tags not at last line")
            return False
        else:
            print("✅ Correctly did NOT find comment with tags not at last line")
        
        print("🎉 All focused search tests passed!")
        print("✅ search_comments now ONLY looks at last line - clean and predictable!")
        return True
        
    except Exception as e:
        print(f"❌ Test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    test_focused_search()
