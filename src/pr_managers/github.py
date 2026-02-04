"""
GitHub PR Comment Manager Implementation

This module provides a GitHub implementation of the PR comment manager interface,
extracting proven patterns from the legacy GitHubRepo class.
"""

import os
import re
import time
import requests
from typing import List, Dict, Any, Optional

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
    
    def __init__(self, token: str = None, repo_name: str = None):
        """
        Initialize the GitHub PR comment manager.
        
        Args:
            token (str): GitHub token for authentication
            repo_name (str): Default repository in format "owner/repo"
        """
        # Get GitHub token from parameter or environment
        self.token = token
        if not self.token:
            self.token = os.getenv("GITHUB_TOKEN")
        if not self.token:
            self.token = os.getenv("IAC_CI_GITHUB_TOKEN")

        if not self.token:
            raise ValueError("GitHub token not found in environment variables (GITHUB_TOKEN or IAC_CI_GITHUB_TOKEN)")
        
        # Set default repository (configurable via environment)
        default_repo = repo_name or os.getenv("IAC_CI_DEFAULT_REPO", "williaumwu/test-pr-comments")
        super().__init__(default_repo=default_repo)
        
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
    
    def _construct_url(self, owner: str, repo: str, pr_number: int, endpoint: str) -> str:
        """Construct GitHub API URL for PR comments."""
        # For PR comments, GitHub uses the issues endpoint, not pulls endpoint
        if endpoint == "comments":
            return f'https://api.github.com/repos/{owner}/{repo}/issues/{pr_number}/comments'
        else:
            return f'https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}/{endpoint}'
    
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
    
    def search_comments(self, repo: str, pr_number: int, search_str: str, tags: List[str] = None) -> List[int]:
        """
        Search for comments by tag block at LAST LINE only.
        
        Always looks at the last line for tag blocks - no whole body searching.
        
        Args:
            repo (str): Repository name in format "owner/repo"
            pr_number (int): Pull request number
            search_str (str): The main search string (###search_str###)
            tags (List[str]): Optional list of tags that must be present
            
        Returns:
            List[int]: List of comment IDs with matching tag blocks at last line
        """
        repo = repo or self.default_repo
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
        
            # Filter comments by tag block at last line only
            for comment in data:
                comment_body = comment.get('body', '')
                
                # Always check last line for tag block
                if self._has_tag_block_at_last_line(comment_body, search_str, tags):
                    matching_comment_ids.append(comment['id'])
            
            # For testing with mocks, don't continue pagination if we have data
            # In real scenarios, GitHub API would return empty list for subsequent pages
            if len(data) < 30:  # Last page
                break
                
            page += 1
        
        return matching_comment_ids
    
    def _has_tag_block_at_last_line(self, comment_body: str, search_str: str, tags: List[str] = None) -> bool:
        """Check if comment has tag block at last line with optional tag matching."""
        lines = comment_body.strip().split('\n')
        if not lines:
            return False
        
        # Find the last non-empty line
        last_line = None
        for line in reversed(lines):
            if line.strip():
                last_line = line.strip()
                break
        
        if not last_line:
            return False
        
        # Check if last line is a tag block with the search string
        pattern = rf'^###{re.escape(search_str)}###\s*(.*)$'
        match = re.match(pattern, last_line)
        
        if not match:
            return False
        
        # If tags specified, check if all required tags are present
        if tags:
            tags_str = match.group(1).strip()
            existing_tags = [tag.strip() for tag in tags_str.split() if tag.startswith('#')]
            existing_tags = [tag[1:] for tag in existing_tags]  # Remove # prefix
            
            required_tags = [tag.strip() for tag in tags if tag.strip()]
            return all(tag in existing_tags for tag in required_tags)
        
        # If no tags specified, just matching search_str is enough
        return True
    
    def create_comment(self, repo: str, pr_number: int, body: str) -> Dict[str, Any]:
        """
        Create a new comment on a pull request.
        
        Uses proven patterns from legacy add_pr_comment() method.
        """
        repo = repo or self.default_repo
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
        repo = repo or self.default_repo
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
        repo = repo or self.default_repo
        owner, repo_name = self._parse_repo(repo)
        url = f'https://api.github.com/repos/{owner}/{repo_name}/issues/comments/{comment_id}'
        
        response = self._make_request_with_retry('DELETE', url)
        
        if response.status_code == 204:
            return True
        else:
            self._handle_response_error(response, "delete comment", comment_id)

    def upsert_comment(self, repo: str, pr_number: int, search_str: str, comment_body: str, tags: List[str]) -> Dict[str, Any]:
        """
        Add comment if not found, update/clobber if found.
        """
        repo = repo or self.default_repo
        
        # Search for existing comments
        comment_ids = self.search_comments(repo, pr_number, search_str, tags)
        
        if comment_ids:
            # Update/clobber existing comment
            comment_id = comment_ids[0]
            full_body = f"{comment_body}\n\n{self.format_tags(search_str, tags)}"
            success = self.update_comment(repo, comment_id, full_body)
            return {
                "id": comment_id,
                "status": success,
                "action": "updated"
            }
        else:
            # Create new comment
            full_body = f"{comment_body}\n\n{self.format_tags(search_str, tags)}"
            result = self.create_comment(repo, pr_number, full_body)
            result["action"] = "created"
            return result

    
