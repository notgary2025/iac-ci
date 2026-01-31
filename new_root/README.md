# ABC PR Managers Implementation - GitHub Focus

A complete implementation of the PR Comment Managers system that provides a unified interface for managing pull request comments on GitHub, with proven patterns extracted from the legacy GitHubRepo class.

## Overview

This implementation extracts proven patterns from the legacy GitHubRepo class and provides:

- **Abstract Base Interface**: `PRCommentManagerBase` defining the contract for all implementations
- **GitHub Implementation**: `GitHubPRCommentManager` with full functionality extracted from legacy code
- **Comprehensive Testing**: Full parametrized test suite following specifications

## Architecture

```
src/pr_managers/
├── __init__.py          # Package exports
├── base.py              # PRCommentManagerBase ABC
└── github.py            # GitHubPRCommentManager implementation

tests/pr_managers/
├── __init__.py
└── test_github_pr_manager.py  # Comprehensive GitHub tests

tests/conftest.py              # Shared test fixtures
```

## Key Features

### GitHubPRCommentManager

Extracts proven patterns from legacy GitHubRepo class:

- **URL Construction**: `f"https://api.github.com/repos/{owner}/{repo}/pulls/{pr_number}/comments"`
- **Authentication**: `{'Authorization': f'token {github_token}'}` pattern
- **Pagination**: Proven `get_pr_comments()` pagination logic with 30 items per page
- **Comment Search**: Tag filtering from `_filter_comment_by_tag()` method
- **Error Handling**: Status code checking with detailed error messages including comment_id
- **Rate Limiting**: Retry logic with exponential backoff
- **Environment Loading**: Support for `.env` files with `python-dotenv`

### Return Types (per specifications)

- `search_comments()`: `List[int]` - comment IDs
- `create_comment()`: `Dict[str, Any]` - `{"id": int, "status": True}`
- `update_comment()`: `bool` - success status
- `delete_comment()`: `bool` - success status

### Error Handling

- No try/except blocks in tests (per specifications)
- Error messages include comment_id for traceability
- Custom exceptions for different error types (404, 401, 403, etc.)
- Exceptions propagate for test visibility

## Configuration

### Environment Variables

```bash
# GitHub Token (required)
GITHUB_TOKEN=your_github_token_here

# Optional: Custom .env file path
# Default: /tmp/.credentials/github/williamwu/config0-tf-pull-pr.token.env
```

### Test Configuration

From `.instructions.yaml` specifications:

```yaml
github:
  repo: "williaumwu/test-pr-comments"
  test_pr_number: 1
  token_env_file: "/tmp/.credentials/github/williamwu/config0-tf-pull-pr.token.env"
```

## Usage

### Basic Usage

```python
from pr_managers import GitHubPRCommentManager

# Initialize with default .env file
manager = GitHubPRCommentManager()

# Or specify custom .env file
manager = GitHubPRCommentManager("/path/to/custom/.env")

# Search for comments
comment_ids = manager.search_comments("owner/repo", 123, "search_string")

# Create a comment
result = manager.create_comment("owner/repo", 123, "Comment body")

# Update a comment
success = manager.update_comment("owner/repo", 456, "Updated body")

# Delete a comment
success = manager.delete_comment("owner/repo", 456)
```

### Using the ABC Interface

```python
from pr_managers.base import PRCommentManagerBase
from pr_managers.github import GitHubPRCommentManager

def process_comments(manager: PRCommentManagerBase, repo: str, pr_number: int):
    """Work with any PR comment manager implementation"""
    
    # Search for existing comments
    comment_ids = manager.search_comments(repo, pr_number, "status")
    
    # Create new comment
    result = manager.create_comment(repo, pr_number, "New status update")
    
    return result

# Use with GitHub implementation
github_manager = GitHubPRCommentManager()
result = process_comments(github_manager, "owner/repo", 123)
```

## Testing

### Running Tests

```bash
# Install dependencies
pip install -r requirements.txt

# Run all tests
pytest

# Run only GitHub tests
pytest tests/pr_managers/test_github_pr_manager.py

# Run with verbose output
pytest -v

# Run integration tests (requires real API access)
pytest --integration
```

### Test Scenarios

The comprehensive test suite includes:

- **search_found**: Mock requests.get returns comments with matching search_string
- **search_not_found**: Mock requests.get returns comments, no matches
- **create**: Mock requests.post returns 201 with comment id
- **update**: Mock requests.patch returns 200
- **delete**: Mock requests.delete returns 204
- **error_cases**: Test 404/401 responses raise exceptions
- **rate_limit**: Test retry logic with rate limiting
- **pagination**: Test multi-page comment retrieval

### Test Markers

```bash
# Run only unit tests
pytest -m unit

# Run only integration tests
pytest -m integration

# Run GitHub-specific tests
pytest -m github
```

## Installation

```bash
# Clone the repository
git clone <repository_url>
cd <repository_directory>

# Install dependencies
pip install -r requirements.txt

# Run tests to verify installation
pytest tests/pr_managers/test_github_pr_manager.py
```

## Development

### Adding New Platform Implementations

The ABC interface is ready for future platform implementations. To add a new platform:

1. Create new class inheriting from `PRCommentManagerBase`
2. Implement all abstract methods
3. Add comprehensive tests
4. Update package `__init__.py` exports

Example:

```python
from .base import PRCommentManagerBase

class NewPlatformPRCommentManager(PRCommentManagerBase):
    def search_comments(self, repo: str, pr_number: int, search_string: str) -> List[int]:
        # Implementation here
        pass
    
    # ... implement other abstract methods
```

## Legacy Code Patterns Used

This implementation extracts these proven patterns from the legacy GitHubRepo class:

1. **Comment Search with Tag Filtering**: `_filter_comment_by_tag()` method logic
2. **Pagination Handling**: `get_pr_comments()` pagination with page/per_page parameters
3. **URL Construction**: Proven GitHub API URL building patterns
4. **Authentication Headers**: `{'Authorization': f'token {github_token}'}` pattern
5. **Error Response Handling**: Status code checking and detailed logging
6. **Rate Limiting**: Retry logic with exponential backoff
7. **Environment Loading**: Support for credential files

## Dependencies

- `requests`: HTTP client for API calls
- `pytest`: Testing framework
- `pytest-mock`: Mocking support for tests
- `python-dotenv`: Environment variable loading from .env files
- `typing`: Type hints support

## License

This implementation follows the same license as the original project.
