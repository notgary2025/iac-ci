"""
Abstract Base Class for PR Comment Managers

This module defines the abstract interface that all PR comment managers must implement.
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional


class PRCommentManagerBase(ABC):
    """
    Abstract base class for pull request comment managers.
    
    This class defines the interface that all PR comment manager implementations
    must follow, providing a consistent API across different platforms like
    GitHub, GitLab, and Bitbucket.
    """
    
    @abstractmethod
    def search_comments(self, repo: str, pr_number: int, search_string: str) -> List[int]:
        """
        Search for comments in a pull request that contain the specified string.
        
        Args:
            repo (str): Repository name in format "owner/repo"
            pr_number (int): Pull request number
            search_string (str): String to search for in comment bodies
            
        Returns:
            List[int]: List of comment IDs that contain the search string
        """
        pass
    
    @abstractmethod  
    def create_comment(self, repo: str, pr_number: int, body: str) -> Dict[str, Any]:
        """
        Create a new comment on a pull request.
        
        Args:
            repo (str): Repository name in format "owner/repo"
            pr_number (int): Pull request number
            body (str): Comment body text
            
        Returns:
            Dict[str, Any]: Dictionary containing comment info with keys:
                - id (int): Comment ID
                - status (bool): Success status
        """
        pass
        
    @abstractmethod
    def update_comment(self, repo: str, comment_id: int, body: str) -> bool:
        """
        Update an existing comment.
        
        Args:
            repo (str): Repository name in format "owner/repo"
            comment_id (int): ID of comment to update
            body (str): New comment body text
            
        Returns:
            bool: True if update was successful, False otherwise
        """
        pass
        
    @abstractmethod
    def delete_comment(self, repo: str, comment_id: int) -> bool:
        """
        Delete a comment.
        
        Args:
            repo (str): Repository name in format "owner/repo"
            comment_id (int): ID of comment to delete
            
        Returns:
            bool: True if deletion was successful, False otherwise
        """
        pass
