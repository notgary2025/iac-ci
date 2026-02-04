# Test Examples and Patterns

This document provides practical examples and patterns for writing tests in the IAC-CI project.

## Unit Test Examples

### Basic Unit Test Pattern

```python
import pytest
from unittest.mock import Mock, patch
from src.pr_managers.github import GitHubPRCommentManager

class TestGitHubPRCommentManager:
    
    @pytest.fixture
    def manager(self):
        """Create a GitHubPRCommentManager instance for testing"""
        with patch.dict('os.environ', {'IAC_CI_GITHUB_TOKEN': 'test_token'}):
            return GitHubPRCommentManager()
    
    @pytest.fixture
    def mock_response(self):
        """Create a mock response object"""
        response = Mock()
        response.status_code = 200
        response.json.return_value = {"id": 12345, "status": True}
        return response
    
    def test_search_comments_found(self, manager, mock_response):
        """Test search_comments when comments are found"""
        # Arrange
        mock_response.json.return_value = [
            {"id": 123, "body": "Some comment\n\n###test### #tag1 #tag2"},
            {"id": 456, "body": "Another comment\n\n###other### #tag3"}
        ]
        
        # Act
        with patch.object(manager, '_make_request_with_retry', return_value=mock_response):
            result = manager.search_comments("owner/repo", 1, "test")
        
        # Assert
        assert result == [123]
```

### Error Handling Test

```python
def test_search_comments_api_error(self, manager):
    """Test search_comments when API returns error"""
    # Arrange
    mock_response = Mock()
    mock_response.status_code = 404
    mock_response.text = "Not Found"
    
    # Act & Assert
    with patch.object(manager, '_make_request_with_retry', return_value=mock_response):
        with pytest.raises(Exception, match="Resource not found"):
            manager.search_comments("owner/repo", 1, "test")
```

### Pagination Test

```python
def test_search_comments_pagination(self, manager):
    """Test search_comments with pagination"""
    # Arrange
    first_page = Mock()
    first_page.status_code = 200
    first_page.json.return_value = [{"id": i, "body": f"Comment {i}\n\n###test###"} for i in range(30)]
    
    second_page = Mock()
    second_page.status_code = 200
    second_page.json.return_value = []
    
    # Act
    with patch.object(manager, '_make_request_with_retry') as mock_request:
        mock_request.side_effect = [first_page, second_page]
        result = manager.search_comments("owner/repo", 1, "test")
    
    # Assert
    assert len(result) == 30
    assert mock_request.call_count == 2
```

### Tag Management Test

```python
def test_has_tag_block_at_last_line_with_tags(self, manager):
    """Test _has_tag_block_at_last_line with tags"""
    # Arrange
    comment_body = "Some comment text\n\n###iac-ci### #github #database"
    
    # Act
    result = manager._has_tag_block_at_last_line(comment_body, "iac-ci", ["github"])
    
    # Assert
    assert result is True

def test_has_tag_block_at_last_line_missing_tags(self, manager):
    """Test _has_tag_block_at_last_line with missing tags"""
    # Arrange
    comment_body = "Some comment text\n\n###iac-ci### #github #database"
    
    # Act
    result = manager._has_tag_block_at_last_line(comment_body, "iac-ci", ["aws"])
    
    # Assert
    assert result is False
```

## API Test Examples

### Basic API Test

```python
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
        
        return True
        
    except Exception as e:
        print(f"❌ Test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    test_focused_search()
```

### Workflow API Test

```python
def test_simplified_api():
    """Test the simplified API"""
    
    try:
        github_token = os.getenv("IAC_CI_GITHUB_TOKEN")
        if not github_token:
            print("❌ IAC_CI_GITHUB_TOKEN not found in environment")
            return False
            
        manager = GitHubPRCommentManager(token=github_token, repo_name="williaumwu/test-pr-comments")
        pr_number = 1
        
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
        
        return True
        
    except Exception as e:
        print(f"❌ Test failed: {e}")
        return False
```

## Integration Test Examples

### Basic Integration Test

```python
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
```

## Storage Test Examples

### S3 Storage Test

```python
import pytest
from unittest.mock import Mock, patch
from src.storage.s3_base import S3BaseStorage

class TestS3BaseStorage:
    
    @pytest.fixture
    def storage(self):
        """Create S3BaseStorage instance for testing"""
        with patch('boto3.client'):
            return S3BaseStorage(bucket_name="test-bucket")
    
    @pytest.fixture
    def mock_s3_client(self):
        """Create mock S3 client"""
        client = Mock()
        client.head_bucket.return_value = {}
        client.put_object.return_value = {}
        client.get_object.return_value = {
            'Body': Mock(),
            'ContentLength': 1024
        }
        return client
    
    def test_store_file_success(self, storage, mock_s3_client):
        """Test successful file storage"""
        # Arrange
        with patch.object(storage, 's3_client', mock_s3_client):
            file_data = b"test file content"
            object_key = "test/file.txt"
            
            # Act
            result = storage.store_file(object_key, file_data)
            
            # Assert
            assert result['status'] is True
            assert 'url' in result
            assert 'size' in result
            mock_s3_client.put_object.assert_called_once()
    
    def test_store_file_error(self, storage, mock_s3_client):
        """Test file storage with error"""
        # Arrange
        mock_s3_client.put_object.side_effect = Exception("S3 error")
        with patch.object(storage, 's3_client', mock_s3_client):
            file_data = b"test file content"
            object_key = "test/file.txt"
            
            # Act & Assert
            with pytest.raises(Exception, match="S3 error"):
                storage.store_file(object_key, file_data)
```

### Temporary Storage Test

```python
class TestTmpBucketDB:
    
    @pytest.fixture
    def tmp_storage(self):
        """Create temporary storage instance"""
        with patch('boto3.client'):
            return TmpBucketDB(bucket_name="test-tmp-bucket")
    
    def test_store_temp_file(self, tmp_storage):
        """Test storing temporary file"""
        # Arrange
        run_id = "test-run-123"
        file_type = "logs"
        file_data = b"log file content"
        
        # Act
        with patch.object(tmp_storage, 'store_file') as mock_store:
            mock_store.return_value = {
                'status': True,
                'url': 's3://test-bucket/temp/test-run-123/logs/2023-01-01T12:00:00_logs.txt',
                'object_key': 'temp/test-run-123/logs/2023-01-01T12:00:00_logs.txt',
                'size': 1024,
                'timestamp': '2023-01-01T12:00:00'
            }
            
            result = tmp_storage.store_temp_file(run_id, file_type, file_data)
        
        # Assert
        assert result['status'] is True
        assert result['run_id'] == run_id
        assert result['file_type'] == file_type
        assert 'url' in result
```

## Test Patterns and Best Practices

### AAA Pattern (Arrange, Act, Assert)

```python
def test_search_comments_with_pagination(self, manager):
    """Test search_comments with pagination - AAA Pattern"""
    
    # Arrange - Set up test data and mocks
    first_page = Mock()
    first_page.status_code = 200
    first_page.json.return_value = [{"id": i, "body": f"Comment {i}\n\n###test###"} for i in range(30)]
    
    second_page = Mock()
    second_page.status_code = 200
    second_page.json.return_value = []
    
    # Act - Execute the method under test
    with patch.object(manager, '_make_request_with_retry') as mock_request:
        mock_request.side_effect = [first_page, second_page]
        result = manager.search_comments("owner/repo", 1, "test")
    
    # Assert - Verify the results
    assert len(result) == 30
    assert mock_request.call_count == 2
```

### Test Data Builders

```python
class CommentBuilder:
    """Builder for creating test comment data"""
    
    def __init__(self):
        self.id = 123
        self.body = "Test comment"
        self.tags = []
        self.search_string = "test"
    
    def with_id(self, comment_id):
        self.id = comment_id
        return self
    
    def with_body(self, body):
        self.body = body
        return self
    
    def with_tags(self, tags, search_string="test"):
        self.tags = tags
        self.search_string = search_string
        return self
    
    def build(self):
        """Build comment with tag block at last line"""
        if self.tags:
            tag_line = f"###{self.search_string}### #{' #'.join(self.tags)}"
            body_with_tags = f"{self.body}\n\n{tag_line}"
        else:
            body_with_tags = f"{self.body}\n\n###{self.search_string}###"
        
        return {
            "id": self.id,
            "body": body_with_tags
        }

# Usage in tests
def test_search_comments_multiple_tags(self, manager):
    """Test search_comments with multiple tags"""
    # Arrange
    comment1 = CommentBuilder().with_id(1).with_tags(["production", "aws"]).build()
    comment2 = CommentBuilder().with_id(2).with_tags(["development", "aws"]).build()
    comment3 = CommentBuilder().with_id(3).with_tags(["production", "gcp"]).build()
    
    mock_response = Mock()
    mock_response.json.return_value = [comment1, comment2, comment3]
    
    # Act
    with patch.object(manager, '_make_request_with_retry', return_value=mock_response):
        result = manager.search_comments("owner/repo", 1, "test", ["production", "aws"])
    
    # Assert
    assert result == [1]  # Only comment1 has both tags
```

### Custom Test Matchers

```python
class CommentMatcher:
    """Custom matcher for comment validation"""
    
    @staticmethod
    def has_tag_block(comment_body, search_string, tags=None):
        """Check if comment has expected tag block"""
        lines = comment_body.strip().split('\n')
        if not lines:
            return False
        
        # Find last non-empty line
        last_line = None
        for line in reversed(lines):
            if line.strip():
                last_line = line.strip()
                break
        
        if not last_line:
            return False
        
        # Check tag block format
        import re
        pattern = rf'^###{re.escape(search_string)}###\s*(.*)$'
        match = re.match(pattern, last_line)
        
        if not match:
            return False
        
        # Check tags if specified
        if tags:
            tags_str = match.group(1).strip()
            existing_tags = [tag.strip()[1:] for tag in tags_str.split() if tag.startswith('#')]
            return all(tag in existing_tags for tag in tags)
        
        return True

# Usage in tests
def test_comment_tag_validation(self):
    """Test custom comment matcher"""
    comment_body = "Some comment\n\n###deployment### #production #aws"
    
    assert CommentMatcher.has_tag_block(comment_body, "deployment", ["production"])
    assert CommentMatcher.has_tag_block(comment_body, "deployment", ["production", "aws"])
    assert not CommentMatcher.has_tag_block(comment_body, "deployment", ["gcp"])
    assert not CommentMatcher.has_tag_block(comment_body, "staging")
```

### Parameterized Tests

```python
import pytest

@pytest.mark.parametrize("search_string,tags,expected_count", [
    ("test", ["tag1"], 1),
    ("test", ["tag1", "tag2"], 1),
    ("test", ["missing"], 0),
    ("other", ["tag1"], 0),
])
def test_search_comments_parametrized(self, manager, search_string, tags, expected_count):
    """Test search_comments with different parameters"""
    # Arrange
    comment = CommentBuilder().with_id(1).with_tags(["tag1", "tag2"], "test").build()
    
    mock_response = Mock()
    mock_response.json.return_value = [comment]
    
    # Act
    with patch.object(manager, '_make_request_with_retry', return_value=mock_response):
        result = manager.search_comments("owner/repo", 1, search_string, tags)
    
    # Assert
    assert len(result) == expected_count
```

### Test Utilities

```python
class TestUtils:
    """Utility functions for testing"""
    
    @staticmethod
    def create_mock_github_response(status_code=200, json_data=None, text=""):
        """Create mock GitHub API response"""
        response = Mock()
        response.status_code = status_code
        response.text = text
        if json_data:
            response.json.return_value = json_data
        return response
    
    @staticmethod
    def create_unique_search_string():
        """Create unique search string for testing"""
        import time
        import uuid
        return f"test-{int(time.time())}-{uuid.uuid4()[:8]}"
    
    @staticmethod
    def assert_comment_structure(comment):
        """Assert comment has required structure"""
        assert 'id' in comment
        assert 'body' in comment
        assert isinstance(comment['id'], int)
        assert isinstance(comment['body'], str)

# Usage in tests
def test_create_comment_success(self, manager):
    """Test successful comment creation"""
    # Arrange
    mock_response = TestUtils.create_mock_github_response(
        status_code=201,
        json_data={"id": 12345}
    )
    
    # Act
    with patch.object(manager, '_make_request_with_retry', return_value=mock_response):
        result = manager.create_comment("owner/repo", 123, "Test comment")
    
    # Assert
    assert result['id'] == 12345
    assert result['status'] is True
```

## Error Testing Patterns

### Exception Testing

```python
def test_api_error_handling(self, manager):
    """Test various API error scenarios"""
    
    error_scenarios = [
        (404, "Not Found", "Resource not found"),
        (401, "Unauthorized", "Unauthorized"),
        (403, "Forbidden", "Forbidden"),
        (500, "Internal Server Error", "HTTP 500"),
    ]
    
    for status_code, error_text, expected_message in error_scenarios:
        # Arrange
        mock_response = TestUtils.create_mock_github_response(
            status_code=status_code,
            text=error_text
        )
        
        # Act & Assert
        with patch.object(manager, '_make_request_with_retry', return_value=mock_response):
            with pytest.raises(Exception, match=expected_message):
                manager.search_comments("owner/repo", 1, "test")
```

### Timeout and Retry Testing

```python
def test_retry_logic(self, manager):
    """Test retry logic for failed requests"""
    
    # Arrange
    attempts = 0
    def failing_request(*args, **kwargs):
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise requests.exceptions.RequestException("Network error")
        return TestUtils.create_mock_github_response()
    
    # Act
    with patch('requests.request', side_effect=failing_request):
        with patch('time.sleep'):  # Mock sleep to speed up test
            result = manager.search_comments("owner/repo", 1, "test")
    
    # Assert
    assert attempts == 3  # Should have retried 2 times + 1 success
```

These examples provide comprehensive patterns for writing effective tests in the IAC-CI project, covering unit tests, API tests, integration tests, and various testing scenarios.
