"""
GitHub PR Comment Manager Implementation

This module provides a GitHub implementation of the PR comment manager interface,
extracting proven patterns from the legacy GitHubRepo class.
"""

import os
import requests
import time
from typing import List, Dict, Any

from .base import PRCommentManagerBase


class GitHubPRCommentManager(PRCommentManagerBase):
    """
    GitHub implementation of PR comment manager.
    
    This class uses proven patterns from the legacy GitHubRepo class including:
    - URL construction patterns
    - Authentication header patterns  
    - Pagination handling
    - Comment search with tag filtering
    - Error response handling
    """
    
    def __init__(self, token: str = None):
        """
        Initialize the GitHub PR comment manager.
        
        Args:
            env_file (str): Path to .env file containing GitHub token
        """
        # Get GitHub token from environment
        self.token = token

        if not self.token:
            self.token = os.getenv("GITHUB_TOKEN")

        if not self.token:
            raise ValueError("GITHUB_TOKEN not found in environment variables")
        
        # Set base headers for authentication (proven pattern from legacy code)
        self.headers = {'Authorization': f'token {self.token}'}
        
        # Rate limiting configuration
        self.rate_limit_delay = 1.0  # seconds between requests
        self.max_retries = 3
        
    def _parse_repo(self, repo: str) -> tuple:
        """
        Parse repository string into owner and repo name.
        
        Args:
            repo (str): Repository in format "owner/repo"
            
        Returns:
            tuple: (owner, repo_name)
        """
        if '/' not in repo:
            raise ValueError("Repository must be in format 'owner/repo'")
        
        parts = repo.split('/', 1)
        return parts[0], parts[1]
    
    def _construct_url(self, owner: str, repo_name: str, pr_number: int, endpoint: str = "") -> str:
        """
        Construct GitHub API URL (proven pattern from legacy code).
        
        Args:
            owner (str): Repository owner
            repo_name (str): Repository name
            pr_number (int): Pull request number
            endpoint (str): Additional endpoint path
            
        Returns:
            str: Complete GitHub API URL
        """
        base_url = f'https://api.github.com/repos/{owner}/{repo_name}/pulls/{pr_number}'
        if endpoint:
            return f'{base_url}/{endpoint}'
        return base_url
    
    def _handle_response_error(self, response: requests.Response, operation: str, comment_id: int = None):
        """
        Handle error responses with logging (proven pattern from legacy code).
        
        Args:
            response (requests.Response): HTTP response object
            operation (str): Description of operation being performed
            comment_id (int, optional): ID of comment being operated on
        """
        comment_info = f" for comment {comment_id}" if comment_id else ""
        
        if response.status_code == 404:
            raise Exception(f"Resource not found{comment_info} during {operation}: {response.text}")
        elif response.status_code == 401:
            raise Exception(f"Unauthorized{comment_info} during {operation}: {response.text}")
        elif response.status_code == 403:
            raise Exception(f"Forbidden{comment_info} during {operation}: {response.text}")
        else:
            raise Exception(f"HTTP {response.status_code}{comment_info} during {operation}: {response.text}")
    
    def _make_request_with_retry(self, method: str, url: str, **kwargs) -> requests.Response:
        """
        Make HTTP request with retry logic and rate limiting.
        
        Args:
            method (str): HTTP method
            url (str): Request URL
            **kwargs: Additional arguments for requests
            
        Returns:
            requests.Response: HTTP response
        """
        for attempt in range(self.max_retries):
            try:
                response = requests.request(method, url, headers=self.headers, **kwargs)
                
                # Handle rate limiting
                if response.status_code == 403 and 'rate limit' in response.text.lower():
                    if attempt < self.max_retries - 1:
                        time.sleep(self.rate_limit_delay * (attempt + 1))
                        continue
                
                return response
                
            except requests.exceptions.RequestException as e:
                if attempt < self.max_retries - 1:
                    time.sleep(self.rate_limit_delay * (attempt + 1))
                    continue
                raise Exception(f"Request failed after {self.max_retries} attempts: {str(e)}")
        
        raise Exception(f"Request failed after {self.max_retries} attempts")
    
    def search_comments(self, repo: str, pr_number: int, search_string: str) -> List[int]:
        """
        Search for comments containing the specified string.
        
        Uses proven pagination patterns from legacy get_pr_comments() method.
        """
        owner, repo_name = self._parse_repo(repo)
        url = self._construct_url(owner, repo_name, pr_number, "comments")
        
        matching_comment_ids = []
        page = 1
        
        while True:
            # Paginated request (proven pattern from legacy code)
            response = self._make_request_with_retry(
                'GET', 
                url,
                params={'page': page, 'per_page': 30}
            )
            
            if response.status_code != 200:
                self._handle_response_error(response, f"search comments page {page}")
            
            data = response.json()
            if not data:  # No more pages
                break
        
            # Filter comments by search string (proven pattern from _filter_comment_by_tag)
            for comment in data:
                if search_string in comment.get('body', ''):
                    matching_comment_ids.append(comment['id'])
            
            # For testing with mocks, don't continue pagination if we have data
            # In real scenarios, GitHub API would return empty list for subsequent pages
            if len(data) < 30:  # Last page
                break
                
            page += 1
        
        return matching_comment_ids
    
    def create_comment(self, repo: str, pr_number: int, body: str) -> Dict[str, Any]:
        """
        Create a new comment on a pull request.
        
        Uses proven patterns from legacy add_pr_comment() method.
        """
        owner, repo_name = self._parse_repo(repo)
        # Use issues comments endpoint for general PR comments (not review comments)
        url = f'https://api.github.com/repos/{owner}/{repo_name}/issues/{pr_number}/comments'
        
        response = self._make_request_with_retry(
            'POST',
            url,
            json={'body': body}
        )
        
        if response.status_code == 201:
            comment_data = response.json()
            return {
                "id": comment_data['id'],
                "status": True
            }
        else:
            self._handle_response_error(response, "create comment")
    
    def update_comment(self, repo: str, comment_id: int, body: str) -> bool:
        """
        Update an existing comment.
        
        Uses proven patterns from legacy update_pr_comment() method.
        """
        owner, repo_name = self._parse_repo(repo)
        url = f'https://api.github.com/repos/{owner}/{repo_name}/issues/comments/{comment_id}'
        
        response = self._make_request_with_retry(
            'PATCH',
            url,
            json={'body': body}
        )
        
        if response.status_code == 200:
            return True
        else:
            self._handle_response_error(response, "update comment", comment_id)
    
    def delete_comment(self, repo: str, comment_id: int) -> bool:
        """
        Delete a comment.
        
        Uses proven patterns from legacy delete_pr_comment() method.
        """
        owner, repo_name = self._parse_repo(repo)
        url = f'https://api.github.com/repos/{owner}/{repo_name}/issues/comments/{comment_id}'
        
        response = self._make_request_with_retry('DELETE', url)
        
        if response.status_code == 204:
            return True
        else:
            self._handle_response_error(response, "delete comment", comment_id)
