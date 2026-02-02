#!/usr/bin/env python

"""
RunsDB implementation for iac-ci-runs table.
"""

from typing import Dict, Any, Optional
from datetime import datetime

from .dynamo_base import DynamoDBBase


class RunsDB(DynamoDBBase):
    """
    Database interface for iac-ci-runs table.
    
    Key pattern: <run_id>:inputs
    
    This table stores run parameter data and initial run information
    for persistence and retrieval during platform execution.
    """
    
    def __init__(self, **kwargs):
        """
        Initialize RunsDB for iac-ci-runs table.
        
        Args:
            **kwargs: Arguments passed to DynamoDBBase constructor
        """
        super().__init__(table_name="iac-ci-runs", **kwargs)
    
    def _generate_key(self, run_id: str) -> Dict[str, str]:
        """
        Generate the primary key for a run.
        
        Args:
            run_id: The run identifier
            
        Returns:
            Dictionary containing the primary key
        """
        return {"_id": f"{run_id}:inputs"}
    
    def store_run_inputs(self, 
                         run_id: str, 
                         inputs: Dict[str, Any],
                         metadata: Optional[Dict[str, Any]] = None) -> bool:
        """
        Store run inputs and parameters.
        
        Args:
            run_id: The run identifier
            inputs: Dictionary containing run input parameters
            metadata: Optional metadata about the run
            
        Returns:
            True if successful
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        key = self._generate_key(run_id)
        
        item = {
            "run_id": run_id,
            "inputs": inputs,
            "created_at": datetime.utcnow().isoformat() + 'Z',
            "updated_at": datetime.utcnow().isoformat() + 'Z'
        }
        
        if metadata:
            item["metadata"] = metadata
        
        return self.put(key, item)
    
    def get_run_inputs(self, run_id: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve run inputs and parameters.
        
        Args:
            run_id: The run identifier
            
        Returns:
            Run data if found, None otherwise
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        key = self._generate_key(run_id)
        return self.get(key)
    
    def update_run_inputs(self, 
                          run_id: str, 
                          inputs: Optional[Dict[str, Any]] = None,
                          metadata: Optional[Dict[str, Any]] = None) -> bool:
        """
        Update run inputs and/or metadata.
        
        Args:
            run_id: The run identifier
            inputs: Optional new inputs to merge with existing
            metadata: Optional new metadata to merge with existing
            
        Returns:
            True if successful
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        key = self._generate_key(run_id)
        
        updates = {}
        
        if inputs is not None:
            # For simplicity, replace the entire inputs object
            # In production, you might want to merge them
            updates["inputs"] = inputs
        
        if metadata is not None:
            updates["metadata"] = metadata
        
        # Always update the timestamp
        updates["updated_at"] = datetime.utcnow().isoformat() + 'Z'
        
        return self.update(key, updates)
    
    def update_run_status(self, 
                          run_id: str, 
                          status: str,
                          status_message: Optional[str] = None) -> bool:
        """
        Update run status information.
        
        Args:
            run_id: The run identifier
            status: The new status (e.g., 'running', 'completed', 'failed')
            status_message: Optional status message
            
        Returns:
            True if successful
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        key = self._generate_key(run_id)
        
        updates = {
            "status": status,
            "updated_at": datetime.utcnow().isoformat() + 'Z'
        }
        
        if status_message:
            updates["status_message"] = status_message
        
        return self.update(key, updates)
    
    def add_run_result(self, 
                       run_id: str, 
                       result: Dict[str, Any]) -> bool:
        """
        Add or update run result data.
        
        Args:
            run_id: The run identifier
            result: Dictionary containing run results
            
        Returns:
            True if successful
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        key = self._generate_key(run_id)
        
        updates = {
            "result": result,
            "updated_at": datetime.utcnow().isoformat() + 'Z'
        }
        
        return self.update(key, updates)
    
    def get_all_runs(self) -> list:
        """
        Get all runs from the database.
        
        Returns:
            List of all run data
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        return self.scan()
    
    def get_runs_by_status(self, status: str) -> list:
        """
        Get all runs with a specific status.
        
        Args:
            status: The status to filter by
            
        Returns:
            List of runs with the specified status
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        from boto3.dynamodb.conditions import Key
        
        filter_expr = Key("status").eq(status)
        return self.scan(filter_expression=filter_expr)
    
    def delete_run(self, run_id: str) -> bool:
        """
        Delete a run from the database.
        
        Args:
            run_id: The run identifier
            
        Returns:
            True if successful
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        key = self._generate_key(run_id)
        return self.delete(key)
    
    def run_exists(self, run_id: str) -> bool:
        """
        Check if a run exists in the database.
        
        Args:
            run_id: The run identifier
            
        Returns:
            True if run exists, False otherwise
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        run_data = self.get_run_inputs(run_id)
        return run_data is not None
