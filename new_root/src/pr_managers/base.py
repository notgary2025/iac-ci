"""
Abstract Base Class for PR Comment Managers

This module defines the abstract interface that all PR comment managers must implement.
"""

import re
import time
import uuid
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional


class PRCommentManagerBase(ABC):
    """
    Abstract base class for pull request comment managers.
    
    This class defines the interface that all PR comment manager implementations
    must follow, providing a consistent API across different platforms like
    GitHub, GitLab, and Bitbucket.
    """
    
    def __init__(self, default_repo: str = None):
        """
        Initialize the PR comment manager with optional default repository.
        
        Args:
            default_repo (str): Default repository in format "owner/repo"
        """
        self.default_repo = default_repo
    
    @abstractmethod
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

    @abstractmethod
    def upsert_comment(self, repo: str, pr_number: int, search_str: str, comment_body: str, tags: List[str]) -> Dict[str, Any]:
        """
        Add comment if not found, update/clobber if found.
        
        Args:
            repo (str): Repository name in format "owner/repo"
            pr_number (int): Pull request number
            search_str (str): Search string to identify existing comments
            comment_body (str): Comment body text (without tags)
            tags (List[str]): Tags to add at the end of the comment
            
        Returns:
            Dict[str, Any]: Dictionary containing comment info with keys:
                - id (int): Comment ID
                - status (bool): Success status
                - action (str): "created" or "updated"
        """
        pass

    # Platform-Agnostic Tag Management Helper Methods
    
    def generate_search_str(self) -> str:
        """Generate a unique search string for tags."""
        timestamp = int(time.time())
        unique_id = str(uuid.uuid4())[:8]
        return f"iac-ci-{timestamp}-{unique_id}"
    
    def parse_all_tag_blocks(self, comment_body: str) -> List[Dict[str, List[str]]]:
        """Parse all tag blocks from comment body."""
        tag_blocks = []
        pattern = r'^###([^#]+)###\s*(.+)$'
        
        for line in comment_body.split('\n'):
            match = re.match(pattern, line.strip())
            if match:
                search_str = match.group(1).strip()
                tags_str = match.group(2).strip()
                tags = [tag.strip() for tag in tags_str.split() if tag.startswith('#')]
                tags = [tag[1:] for tag in tags]  # Remove # prefix
                tag_blocks.append({'search_str': search_str, 'tags': tags})
        
        return tag_blocks
    
    def find_tag_block(self, comment_body: str, search_str: str) -> Optional[Dict[str, List[str]]]:
        """Find a specific tag block in comment body."""
        tag_blocks = self.parse_all_tag_blocks(comment_body)
        for block in tag_blocks:
            if block['search_str'] == search_str:
                return block
        return None
    
    def format_tags(self, search_str: str, tags: List[str]) -> str:
        """Format tags as a tag block line."""
        clean_tags = [tag.strip() for tag in tags if tag.strip()]
        if not clean_tags:
            return f"###{search_str}###"
        return f"###{search_str}### #{' #'.join(clean_tags)}"
    
    def add_tag_block(self, comment_body: str, search_str: str, tags: List[str]) -> str:
        """Add a new tag block to comment body at the very end."""
        tag_line = self.format_tags(search_str, tags)
        
        # Remove trailing whitespace
        comment_body = comment_body.rstrip()
        
        # Add tag block at the very end
        if comment_body and not comment_body.endswith('\n'):
            comment_body += '\n'
        comment_body += '\n' + tag_line
        
        return comment_body
    
    def update_tag_block(self, comment_body: str, search_str: str, tags: List[str], append: bool = True) -> str:
        """Update an existing tag block in comment body."""
        lines = comment_body.split('\n')
        updated_lines = []
        block_updated = False
        
        for line in lines:
            pattern = rf'^###{re.escape(search_str)}###\s*(.*)$'
            match = re.match(pattern, line.strip())
            
            if match and not block_updated:
                # Extract existing tags
                existing_tags_str = match.group(1).strip()
                existing_tags = [tag.strip() for tag in existing_tags_str.split() if tag.startswith('#')]
                existing_tags = [tag[1:] for tag in existing_tags]  # Remove # prefix
                
                # Update tags
                if append:
                    new_tags = list(set(existing_tags + [tag.strip() for tag in tags if tag.strip()]))
                else:
                    new_tags = [tag.strip() for tag in tags if tag.strip()]
                
                # Format updated tag line
                updated_line = self.format_tags(search_str, new_tags)
                updated_lines.append(updated_line)
                block_updated = True
            else:
                updated_lines.append(line)
        
        if not block_updated:
            # Tag block not found, add new one
            return self.add_tag_block('\n'.join(updated_lines), search_str, tags)
        
        return '\n'.join(updated_lines)
    
    def remove_tags_from_block(self, comment_body: str, search_str: str, tags: List[str], exact: bool = False) -> str:
        """Remove tags from a specific tag block."""
        lines = comment_body.split('\n')
        updated_lines = []
        
        for line in lines:
            pattern = rf'^###{re.escape(search_str)}###\s*(.*)$'
            match = re.match(pattern, line.strip())
            
            if match:
                # Extract existing tags
                existing_tags_str = match.group(1).strip()
                existing_tags = [tag.strip() for tag in existing_tags_str.split() if tag.startswith('#')]
                existing_tags = [tag[1:] for tag in existing_tags]  # Remove # prefix
                
                # Remove tags
                tags_to_remove = [tag.strip() for tag in tags if tag.strip()]
                
                if exact:
                    # Remove only if all tags match exactly
                    if set(existing_tags) == set(tags_to_remove):
                        updated_lines.append(f"###{search_str}###")  # Empty tag block
                    else:
                        updated_lines.append(line)
                else:
                    # Remove matching tags
                    remaining_tags = [tag for tag in existing_tags if tag not in tags_to_remove]
                    updated_line = self.format_tags(search_str, remaining_tags)
                    updated_lines.append(updated_line)
            else:
                updated_lines.append(line)
        
        return '\n'.join(updated_lines)
