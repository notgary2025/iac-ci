#!/usr/bin/env python

"""
Unit tests for PRCommentManagerBase helper methods.
"""

import pytest
from unittest.mock import Mock, patch
import time

from src.pr_managers.base import PRCommentManagerBase


class ConcretePRCommentManager(PRCommentManagerBase):
    """Concrete implementation for testing abstract base class."""
    
    def search_comments(self, repo, pr_number, search_str, tags=None):
        return []
    
    def create_comment(self, repo, pr_number, body):
        return {"id": 1, "status": True}
    
    def update_comment(self, repo, comment_id, body):
        return True
    
    def delete_comment(self, repo, comment_id):
        return True
    
    def upsert_comment(self, repo, pr_number, search_str, comment_body, tags):
        return {"id": 1, "status": True, "action": "created"}


class TestPRCommentManagerBase:
    """Test cases for PRCommentManagerBase helper methods."""
    
    @pytest.fixture
    def manager(self):
        """Create a concrete manager instance for testing."""
        return ConcretePRCommentManager(default_repo="owner/repo")
    
    def test_init_with_default_repo(self):
        """Test initialization with default repository."""
        manager = ConcretePRCommentManager(default_repo="owner/repo")
        assert manager.default_repo == "owner/repo"
    
    def test_init_without_default_repo(self):
        """Test initialization without default repository."""
        manager = ConcretePRCommentManager()
        assert manager.default_repo is None
    
    def test_generate_search_str(self, manager):
        """Test generating unique search string."""
        search_str1 = manager.generate_search_str()
        search_str2 = manager.generate_search_str()
        
        # Should start with iac-ci-
        assert search_str1.startswith("iac-ci-")
        assert search_str2.startswith("iac-ci-")
        
        # Should be unique
        assert search_str1 != search_str2
        
        # Should contain timestamp and UUID
        parts = search_str1.split("-")
        assert len(parts) >= 3
    
    def test_parse_all_tag_blocks_single(self, manager):
        """Test parsing a single tag block."""
        comment_body = "Some comment text\n\n###deployment### #production #aws"
        
        result = manager.parse_all_tag_blocks(comment_body)
        
        assert len(result) == 1
        assert result[0]["search_str"] == "deployment"
        assert result[0]["tags"] == ["production", "aws"]
    
    def test_parse_all_tag_blocks_multiple(self, manager):
        """Test parsing multiple tag blocks."""
        comment_body = """Some comment text
###deployment### #production #aws
More text here
###security### #owasp #scan"""
        
        result = manager.parse_all_tag_blocks(comment_body)
        
        assert len(result) == 2
        assert result[0]["search_str"] == "deployment"
        assert result[0]["tags"] == ["production", "aws"]
        assert result[1]["search_str"] == "security"
        assert result[1]["tags"] == ["owasp", "scan"]
    
    def test_parse_all_tag_blocks_empty(self, manager):
        """Test parsing comment with no tag blocks."""
        comment_body = "Just a regular comment without tags"
        
        result = manager.parse_all_tag_blocks(comment_body)
        
        assert len(result) == 0
    
    def test_parse_all_tag_blocks_no_tags(self, manager):
        """Test parsing tag block without tags."""
        comment_body = "###deployment###"
        
        result = manager.parse_all_tag_blocks(comment_body)
        
        assert len(result) == 1
        assert result[0]["search_str"] == "deployment"
        assert result[0]["tags"] == []
    
    def test_find_tag_block_found(self, manager):
        """Test finding a specific tag block."""
        comment_body = """Some comment text
###deployment### #production #aws
###security### #owasp"""
        
        result = manager.find_tag_block(comment_body, "deployment")
        
        assert result is not None
        assert result["search_str"] == "deployment"
        assert result["tags"] == ["production", "aws"]
    
    def test_find_tag_block_not_found(self, manager):
        """Test finding a tag block that doesn't exist."""
        comment_body = "###deployment### #production #aws"
        
        result = manager.find_tag_block(comment_body, "security")
        
        assert result is None
    
    def test_format_tags_with_tags(self, manager):
        """Test formatting tags into tag block line."""
        result = manager.format_tags("deployment", ["production", "aws", "ec2"])
        
        assert result == "###deployment### #production #aws #ec2"
    
    def test_format_tags_empty(self, manager):
        """Test formatting tags with no tags."""
        result = manager.format_tags("deployment", [])
        
        assert result == "###deployment###"
    
    def test_format_tags_with_whitespace(self, manager):
        """Test formatting tags with whitespace."""
        result = manager.format_tags("deployment", ["  production  ", "aws", "  "])
        
        assert result == "###deployment### #production #aws"
    
    def test_add_tag_block_to_empty_body(self, manager):
        """Test adding tag block to empty comment body."""
        result = manager.add_tag_block("", "deployment", ["production"])
        
        assert "###deployment### #production" in result
    
    def test_add_tag_block_to_existing_body(self, manager):
        """Test adding tag block to existing comment body."""
        comment_body = "Existing comment text."
        
        result = manager.add_tag_block(comment_body, "deployment", ["production"])
        
        assert result.startswith("Existing comment text.")
        assert result.endswith("###deployment### #production")
    
    def test_add_tag_block_removes_trailing_whitespace(self, manager):
        """Test that trailing whitespace is removed."""
        comment_body = "Existing comment text.   \n\n"
        
        result = manager.add_tag_block(comment_body, "deployment", ["production"])
        
        # Should not have excessive whitespace
        assert "   \n\n" not in result
        assert result.endswith("###deployment### #production")
    
    def test_update_tag_block_append(self, manager):
        """Test updating tag block by appending tags."""
        comment_body = "Some text\n###deployment### #production"
        
        result = manager.update_tag_block(comment_body, "deployment", ["aws", "ec2"], append=True)
        
        # Should contain original and new tags
        assert "###deployment###" in result
        assert "#production" in result
        assert "#aws" in result
        assert "#ec2" in result
    
    def test_update_tag_block_replace(self, manager):
        """Test updating tag block by replacing tags."""
        comment_body = "Some text\n###deployment### #production #oldtag"
        
        result = manager.update_tag_block(comment_body, "deployment", ["aws", "ec2"], append=False)
        
        # Should only contain new tags
        assert "###deployment###" in result
        assert "#aws" in result
        assert "#ec2" in result
        assert "#production" not in result
        assert "#oldtag" not in result
    
    def test_update_tag_block_not_found(self, manager):
        """Test updating tag block that doesn't exist."""
        comment_body = "Some text without tags"
        
        result = manager.update_tag_block(comment_body, "deployment", ["production"])
        
        # Should add new tag block
        assert "###deployment### #production" in result
    
    def test_remove_tags_from_block(self, manager):
        """Test removing specific tags from a tag block."""
        comment_body = "Some text\n###deployment### #production #aws #ec2"
        
        result = manager.remove_tags_from_block(comment_body, "deployment", ["aws"])
        
        assert "###deployment###" in result
        assert "#production" in result
        assert "#ec2" in result
        assert "#aws" not in result
    
    def test_remove_tags_from_block_all_tags(self, manager):
        """Test removing all tags from a tag block."""
        comment_body = "Some text\n###deployment### #production #aws"
        
        result = manager.remove_tags_from_block(comment_body, "deployment", ["production", "aws"])
        
        assert "###deployment###" in result
        # No tags should remain
        lines = result.strip().split('\n')
        last_line = lines[-1].strip()
        assert last_line == "###deployment###"
    
    def test_remove_tags_from_block_exact_match(self, manager):
        """Test removing tags with exact match."""
        comment_body = "Some text\n###deployment### #production #aws"
        
        # Only removes if exact match of all tags
        result = manager.remove_tags_from_block(comment_body, "deployment", ["production", "aws"], exact=True)
        
        assert "###deployment###" in result
        # Tags should be removed since exact match
        lines = result.strip().split('\n')
        last_line = lines[-1].strip()
        assert last_line == "###deployment###"
    
    def test_remove_tags_from_block_exact_no_match(self, manager):
        """Test removing tags with exact match that doesn't match."""
        comment_body = "Some text\n###deployment### #production #aws #ec2"
        
        # Should not remove since not exact match
        result = manager.remove_tags_from_block(comment_body, "deployment", ["production", "aws"], exact=True)
        
        # Original line should be unchanged
        assert "#production" in result
        assert "#aws" in result
        assert "#ec2" in result
    
    def test_remove_tags_from_block_not_found(self, manager):
        """Test removing tags from block that doesn't exist."""
        comment_body = "Some text\n###deployment### #production"
        
        # Should leave unchanged
        result = manager.remove_tags_from_block(comment_body, "security", ["owasp"])
        
        assert result == comment_body
