"""
Comprehensive test suite for GitHub PR Comment Manager

This module contains parametrized tests for the GitHubPRCommentManager implementation,
following the specifications from .instructions.yaml without try/except blocks.
"""

import pytest
from unittest.mock import Mock, patch
import requests

from src.pr_managers.github import GitHubPRCommentManager


class TestGitHubPRCommentManager:
    """Test cases for GitHubPRCommentManager"""
    
    @pytest.fixture
    def manager(self):
        """Create a GitHubPRCommentManager instance for testing"""
        with patch.dict('os.environ', {'GITHUB_TOKEN': 'test_token'}):
            return GitHubPRCommentManager()
    
    @pytest.fixture
    def mock_response(self):
        """Create a mock response object"""
        response = Mock()
        response.status_code = 200
        response.json.return_value = {}
        response.text = ""
        return response
    
    # Test search_comments scenarios
    
    def test_search_comments_found(self, manager, mock_response):
        """Test search_comments when matching comments are found"""
        # Mock response with comments containing search string
        mock_response.status_code = 200
        mock_response.json.return_value = [
            {"id": 123, "body": "This is a test comment with search_string"},
            {"id": 456, "body": "Another comment without match"},
            {"id": 789, "body": "search_string found here too"}
        ]
        
        with patch.object(manager, '_make_request_with_retry', return_value=mock_response):
            result = manager.search_comments("owner/repo", 1, "search_string")
            
        assert result == [123, 789]
    
    def test_search_comments_not_found(self, manager, mock_response):
        """Test search_comments when no matching comments are found"""
        # Mock response with comments not containing search string
        mock_response.status_code = 200
        mock_response.json.return_value = [
            {"id": 123, "body": "This is a test comment"},
            {"id": 456, "body": "Another comment without match"}
        ]
        
        with patch.object(manager, '_make_request_with_retry', return_value=mock_response):
            result = manager.search_comments("owner/repo", 1, "search_string")
            
        assert result == []
    
    def test_search_comments_pagination(self, manager, mock_response):
        """Test search_comments with pagination"""
        # First page response (full page)
        first_page_response = Mock()
        first_page_response.status_code = 200
        first_page_response.json.return_value = [
            {"id": 123, "body": "search_string match"}
        ] * 30  # 30 items to trigger pagination
        
        # Second page response (empty to indicate end)
        second_page_response = Mock()
        second_page_response.status_code = 200
        second_page_response.json.return_value = []
        
        with patch.object(manager, '_make_request_with_retry') as mock_request:
            mock_request.side_effect = [first_page_response, second_page_response]
            
            result = manager.search_comments("owner/repo", 1, "search_string")
            
        assert result == [123] * 30
        assert mock_request.call_count == 2
    
    # Test create_comment scenarios
    
    def test_create_comment_success(self, manager, mock_response):
        """Test create_comment when successful"""
        # Mock successful creation response
        mock_response.status_code = 201
        mock_response.json.return_value = {"id": 12345}
        
        with patch('requests.request', return_value=mock_response):
            result = manager.create_comment("owner/repo", 1, "Test comment body")
            
        assert result["id"] == 12345
        assert result["status"] is True
    
    def test_create_comment_error(self, manager, mock_response):
        """Test create_comment when error occurs"""
        # Mock error response
        mock_response.status_code = 422
        mock_response.text = "Validation failed"
        
        with patch('requests.request', return_value=mock_response):
            with pytest.raises(Exception, match="HTTP 422 during create comment"):
                manager.create_comment("owner/repo", 1, "Test comment body")
    
    # Test update_comment scenarios
    
    def test_update_comment_success(self, manager, mock_response):
        """Test update_comment when successful"""
        # Mock successful update response
        mock_response.status_code = 200
        
        with patch('requests.request', return_value=mock_response):
            result = manager.update_comment("owner/repo", 12345, "Updated comment body")
            
        assert result is True
    
    def test_update_comment_error(self, manager, mock_response):
        """Test update_comment when error occurs"""
        # Mock error response
        mock_response.status_code = 404
        mock_response.text = "Comment not found"
        
        with patch('requests.request', return_value=mock_response):
            with pytest.raises(Exception, match="Resource not found for comment 12345 during update comment"):
                manager.update_comment("owner/repo", 12345, "Updated comment body")
    
    # Test delete_comment scenarios
    
    def test_delete_comment_success(self, manager, mock_response):
        """Test delete_comment when successful"""
        # Mock successful deletion response (204 No Content)
        mock_response.status_code = 204
        
        with patch('requests.request', return_value=mock_response):
            result = manager.delete_comment("owner/repo", 12345)
            
        assert result is True
    
    def test_delete_comment_error(self, manager, mock_response):
        """Test delete_comment when error occurs"""
        # Mock error response
        mock_response.status_code = 404
        mock_response.text = "Comment not found"
        
        with patch('requests.request', return_value=mock_response):
            with pytest.raises(Exception, match="Resource not found for comment 12345 during delete comment"):
                manager.delete_comment("owner/repo", 12345)
    
    # Test error handling scenarios
    
    @pytest.mark.parametrize("status_code, error_type", [
        (401, "Unauthorized"),
        (403, "Forbidden"),
        (404, "Resource not found"),
        (500, "HTTP 500")
    ])
    def test_error_cases(self, manager, mock_response, status_code, error_type):
        """Test various error response codes"""
        mock_response.status_code = status_code
        mock_response.text = f"Error message for {status_code}"
        
        with patch('requests.request', return_value=mock_response):
            with pytest.raises(Exception, match=error_type):
                manager.search_comments("owner/repo", 1, "test")
    
    # Test initialization scenarios
    
    def test_init_missing_token(self):
        """Test initialization when GITHUB_TOKEN is missing"""
        with patch.dict('os.environ', {}, clear=True):
            with pytest.raises(ValueError, match="GITHUB_TOKEN not found"):
                GitHubPRCommentManager()
    
    def test_init_success(self):
        """Test successful initialization"""
        with patch.dict('os.environ', {'GITHUB_TOKEN': 'test_token'}):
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
        url = manager._construct_url("owner", "repo", 123, "comments")
        expected = "https://api.github.com/repos/owner/repo/pulls/123/comments"
        assert url == expected
        
        url = manager._construct_url("owner", "repo", 123)
        expected = "https://api.github.com/repos/owner/repo/pulls/123"
        assert url == expected
    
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
        
        with patch('requests.request') as mock_request:
            with patch('time.sleep'):  # Mock sleep to speed up test
                mock_request.side_effect = [rate_limit_response, success_response]
                
                result = manager.search_comments("owner/repo", 1, "test")
                
        assert result == []
        assert mock_request.call_count == 2
