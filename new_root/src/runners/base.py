"""
Abstract Base Class for IaC Runners

This module defines the IaCRunnerBase abstract base class that provides
a common interface for running Infrastructure as Code operations across
different execution environments.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional


class IaCRunnerBase(ABC):
    """
    Abstract base class for IaC runners.
    
    This class defines the common interface that all IaC runners must implement,
    providing a consistent API for triggering builds, getting results, stopping
    builds, and retrieving logs across different execution environments.
    """
    
    @abstractmethod
    def trigger(self, project_name: str, cmd: str) -> str:
        """
        Trigger a build execution.
        
        Args:
            project_name (str): Name of the project to build
            cmd (str): Command to execute in the build environment
            
        Returns:
            str: Build ID for tracking the execution
            
        Raises:
            Exception: If build triggering fails
        """
        pass
    
    @abstractmethod  
    def get(self, build_id: str, include_logs: bool = True, timeout_seconds: Optional[int] = None) -> Dict[str, Any]:
        """
        Get build results and status.
        
        Args:
            build_id (str): Build ID to retrieve results for
            include_logs (bool): Whether to include build logs in results
            timeout_seconds (Optional[int]): Timeout for waiting on build completion
            
        Returns:
            Dict[str, Any]: Build results containing status, logs, and metadata
            
        Raises:
            TimeoutError: If build doesn't complete within timeout
            Exception: If build retrieval fails
        """
        pass
        
    @abstractmethod
    def stop(self, build_id: str) -> bool:
        """
        Stop a running build.
        
        Args:
            build_id (str): Build ID to stop
            
        Returns:
            bool: True if build was successfully stopped, False otherwise
            
        Raises:
            Exception: If stop operation fails
        """
        pass
        
    @abstractmethod
    def get_log(self, build_id: str) -> str:
        """
        Retrieve build logs.
        
        Args:
            build_id (str): Build ID to retrieve logs for
            
        Returns:
            str: Build log content
            
        Raises:
            Exception: If log retrieval fails
        """
        pass
