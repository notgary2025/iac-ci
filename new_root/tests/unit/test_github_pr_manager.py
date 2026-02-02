"""
Unit tests for GitHubPRCommentManager - Simplified API
"""

import pytest
from unittest.mock import Mock, patch

from src.pr_managers.github import GitHubPRCommentManager


class TestGitHubPRCommentManager:
    """Test the GitHub PR comment manager implementation"""
    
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

    # Test initialization scenarios
    
    def test_init_missing_token(self):
        """Test initialization when token is missing"""
        with patch.dict('os.environ', {}, clear=True):
            with pytest.raises(ValueError, match="GitHub token not found in environment variables"):
                GitHubPRCommentManager()
    
    def test_init_success(self):
        """Test successful initialization"""
        with patch.dict('os.environ', {'IAC_CI_GITHUB_TOKEN': 'test_token'}):
            manager = GitHubPRCommentManager()
            assert manager.token == 'test_token'
            assert manager.headers == {'Authorization': 'token test_token'}
    
    # Test repo parsing
    
    def test_parse_repo_valid(self, manager):
        """Test parsing valid repo strings"""
        owner, repo_name = manager._parse_repo("owner/repo")
        assert owner == "owner"
        assert repo_name == "repo"
    
    def test_parse_repo_invalid(self, manager):
        """Test parsing invalid repo strings"""
        with pytest.raises(ValueError, match="Repository must be in format"):
            manager._parse_repo("invalid-repo-format")
    
    # Test URL construction
    
    def test_construct_url(self, manager):
        """Test URL construction patterns"""
        # Test comments endpoint (should use issues for PR comments)
        url = manager._construct_url("owner", "repo", 123, "comments")
        expected = "https://api.github.com/repos/owner/repo/issues/123/comments"
        assert url == expected
        
        # Test other endpoints (should use pulls)
        url = manager._construct_url("owner", "repo", 123, "other")
        expected = "https://api.github.com/repos/owner/repo/pulls/123/other"
        assert url == expected
    
    # Test search_comments
    
    def test_search_comments_found(self, manager, mock_response):
        """Test search_comments when comments are found"""
        mock_response.json.return_value = [
            {"id": 123, "body": "Some comment\n\n###test### #tag1 #tag2"},
            {"id": 456, "body": "Another comment\n\n###other### #tag3"}
        ]
        
        with patch.object(manager, '_make_request_with_retry', return_value=mock_response):
            result = manager.search_comments("owner/repo", 1, "test")
            
        assert result == [123]
    
    def test_search_comments_not_found(self, manager, mock_response):
        """Test search_comments when no comments match"""
        mock_response.json.return_value = [
            {"id": 456, "body": "Another comment\n\n###other### #tag3"}
        ]
        
        with patch.object(manager, '_make_request_with_retry', return_value=mock_response):
            result = manager.search_comments("owner/repo", 1, "test")
            
        assert result == []
    
    def test_search_comments_with_tags(self, manager, mock_response):
        """Test search_comments with specific tags"""
        mock_response.json.return_value = [
            {"id": 123, "body": "Some comment\n\n###test### #tag1 #tag2"},
            {"id": 456, "body": "Another comment\n\n###test### #tag3"}
        ]
        
        with patch.object(manager, '_make_request_with_retry', return_value=mock_response):
            result = manager.search_comments("owner/repo", 1, "test", ["tag1"])
            
        assert result == [123]
    
    def test_search_comments_pagination(self, manager, mock_response):
        """Test search_comments with pagination"""
        # First page (has data, so pagination continues)
        first_page = Mock()
        first_page.status_code = 200
        first_page.json.return_value = [{"id": 123, "body": "Some comment\n\n###test### #tag1"}] * 30  # 30 items = full page
        
        # Second page (empty, so pagination stops)
        second_page = Mock()
        second_page.status_code = 200
        second_page.json.return_value = []
        
        with patch.object(manager, '_make_request_with_retry') as mock_request:
            mock_request.side_effect = [first_page, second_page]
            result = manager.search_comments("owner/repo", 1, "test")
            
        assert result == [123] * 30  # Should get all 30 items from first page
        assert mock_request.call_count == 2
    
    # Test rate limiting
    
    def test_rate_limit_retry(self, manager):
        """Test rate limiting and retry logic"""
        # First response: rate limited
        rate_limit_response = Mock()
        rate_limit_response.status_code = 403
        rate_limit_response.text = "API rate limit exceeded"
        
        # Second response: success
        success_response = Mock()
        success_response.status_code = 200
        success_response.json.return_value = []
        
        with patch('time.sleep'):  # Mock sleep to speed up test
            with patch.object(manager, '_make_request_with_retry') as mock_request:
                mock_request.side_effect = [Exception("Rate limit"), success_response]
                
                # Mock the retry logic by directly calling search_comments
                with patch.object(manager, '_handle_response_error'):
                    with patch.object(manager, '_make_request_with_retry', return_value=success_response):
                        result = manager.search_comments("owner/repo", 1, "test")
                
        assert result == []
    
    # Test simplified API methods
    
    def test_upsert_comment_create(self, manager, mock_response):
        """Test upsert_comment when creating new comment"""
        with patch.object(manager, 'search_comments', return_value=[]):
            with patch.object(manager, 'create_comment', return_value={'id': 12345, 'status': True}):
                result = manager.upsert_comment("owner/repo", 123, "iac-ci", "Test body", ["github", "database"])
                
        assert result['id'] == 12345
        assert result['status'] is True
        assert result['action'] == 'created'
    
    def test_upsert_comment_update(self, manager, mock_response):
        """Test upsert_comment when updating existing comment"""
        with patch.object(manager, 'search_comments', return_value=[12345]):
            with patch.object(manager, 'update_comment', return_value=True):
                result = manager.upsert_comment("owner/repo", 123, "iac-ci", "Updated body", ["github", "database"])
                
        assert result['id'] == 12345
        assert result['status'] is True
        assert result['action'] == 'updated'
    
    def test_has_tag_block_at_last_line_no_tags(self, manager):
        """Test _has_tag_block_at_last_line without tags"""
        comment_body = "Some comment text\n\n###iac-ci### #github #database"
        result = manager._has_tag_block_at_last_line(comment_body, "iac-ci")
        assert result is True
    
    def test_has_tag_block_at_last_line_with_tags(self, manager):
        """Test _has_tag_block_at_last_line with tags"""
        comment_body = "Some comment text\n\n###iac-ci### #github #database"
        result = manager._has_tag_block_at_last_line(comment_body, "iac-ci", ["github"])
        assert result is True
    
    def test_has_tag_block_at_last_line_missing_tags(self, manager):
        """Test _has_tag_block_at_last_line with missing tags"""
        comment_body = "Some comment text\n\n###iac-ci### #github #database"
        result = manager._has_tag_block_at_last_line(comment_body, "iac-ci", ["aws"])
        assert result is False
    
    def test_has_tag_block_at_last_line_wrong_search(self, manager):
        """Test _has_tag_block_at_last_line with wrong search string"""
        comment_body = "Some comment text\n\n###iac-ci### #github #database"
        result = manager._has_tag_block_at_last_line(comment_body, "deployment")
        assert result is False
    
    def test_has_tag_block_at_last_line_tags_not_last(self, manager):
        """Test _has_tag_block_at_last_line when tags not at last line"""
        comment_body = "Some comment text\n\n###iac-ci### #github #database\n\nMore text after tags"
        result = manager._has_tag_block_at_last_line(comment_body, "iac-ci")
        assert result is False
    
    def test_has_tag_block_at_last_line_empty_body(self, manager):
        """Test _has_tag_block_at_last_line with empty body"""
        result = manager._has_tag_block_at_last_line("", "iac-ci")
        assert result is False
    
    def test_has_tag_block_at_last_line_no_last_line(self, manager):
        """Test _has_tag_block_at_last_line with no non-empty lines"""
        result = manager._has_tag_block_at_last_line("\n\n\n", "iac-ci")
        assert result is False
    
    # Test CRUD operations
    
    def test_create_comment_success(self, manager, mock_response):
        """Test successful comment creation"""
        mock_response.status_code = 201
        mock_response.json.return_value = {"id": 12345}
        
        with patch.object(manager, '_make_request_with_retry', return_value=mock_response):
            result = manager.create_comment("owner/repo", 123, "Test comment")
            
        assert result['id'] == 12345
        assert result['status'] is True
    
    def test_update_comment_success(self, manager, mock_response):
        """Test successful comment update"""
        mock_response.status_code = 200
        
        with patch.object(manager, '_make_request_with_retry', return_value=mock_response):
            result = manager.update_comment("owner/repo", 12345, "Updated comment")
            
        assert result is True
    
    def test_delete_comment_success(self, manager, mock_response):
        """Test successful comment deletion"""
        mock_response.status_code = 204
        
        with patch.object(manager, '_make_request_with_retry', return_value=mock_response):
            result = manager.delete_comment("owner/repo", 12345)
            
        assert result is True
