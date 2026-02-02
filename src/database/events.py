#!/usr/bin/env python

"""
EventsDB implementation for iac-ci-events table.
"""

from typing import Dict, Any, List, Optional
from datetime import datetime

from .dynamo_base import DynamoDBBase


class EventsDB(DynamoDBBase):
    """
    Database interface for iac-ci-events table.
    
    Key pattern: <run_id>:<trace_id>-<event_type>
    
    This table stores execution logging events for platform tracking,
    including trace information, event types, and timestamps.
    """
    
    def __init__(self, **kwargs):
        """
        Initialize EventsDB for iac-ci-events table.
        
        Args:
            **kwargs: Arguments passed to DynamoDBBase constructor
        """
        super().__init__(table_name="iac-ci-events", **kwargs)
    
    def _generate_key(self, run_id: str, trace_id: str, event_type: str) -> Dict[str, str]:
        """
        Generate the primary key for an event.
        
        Args:
            run_id: The run identifier
            trace_id: The trace identifier 
            event_type: The type of event
            
        Returns:
            Dictionary containing the primary key
        """
        return {"_id": f"{run_id}:{trace_id}-{event_type}"}
    
    def log_event(self, 
                  run_id: str, 
                  trace_id: str, 
                  event_type: str, 
                  event_data: Dict[str, Any],
                  timestamp: Optional[str] = None) -> bool:
        """
        Log an event to the events table.
        
        Args:
            run_id: The run identifier
            trace_id: The trace identifier
            event_type: The type of event (e.g., 'start', 'end', 'error')
            event_data: Dictionary containing event-specific data
            timestamp: Optional timestamp (defaults to current time)
            
        Returns:
            True if successful
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        if timestamp is None:
            timestamp = datetime.utcnow().isoformat() + 'Z'
        
        key = self._generate_key(run_id, trace_id, event_type)
        
        item = {
            "run_id": run_id,
            "trace_id": trace_id,
            "event_type": event_type,
            "timestamp": timestamp,
            "event_data": event_data
        }
        
        return self.put(key, item)
    
    def get_event(self, run_id: str, trace_id: str, event_type: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve a specific event.
        
        Args:
            run_id: The run identifier
            trace_id: The trace identifier
            event_type: The type of event
            
        Returns:
            Event data if found, None otherwise
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        key = self._generate_key(run_id, trace_id, event_type)
        return self.get(key)
    
    def get_trace_events(self, run_id: str, trace_id: str) -> List[Dict[str, Any]]:
        """
        Get all events for a specific trace within a run.
        
        Args:
            run_id: The run identifier
            trace_id: The trace identifier
            
        Returns:
            List of events for the trace, ordered by timestamp
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        # Use scan with filter since we need to match on run_id and trace_id
        # In a production environment, you might want to add a GSI for better performance
        from boto3.dynamodb.conditions import Key
        
        filter_expr = Key("run_id").eq(run_id) & Key("trace_id").eq(trace_id)
        events = self.scan(filter_expression=filter_expr)
        
        # Sort by timestamp
        events.sort(key=lambda x: x.get('timestamp', ''))
        return events
    
    def get_run_events(self, run_id: str) -> List[Dict[str, Any]]:
        """
        Get all events for a specific run.
        
        Args:
            run_id: The run identifier
            
        Returns:
            List of all events for the run, ordered by timestamp
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        from boto3.dynamodb.conditions import Key
        
        filter_expr = Key("run_id").eq(run_id)
        events = self.scan(filter_expression=filter_expr)
        
        # Sort by timestamp
        events.sort(key=lambda x: x.get('timestamp', ''))
        return events
    
    def get_events_by_type(self, run_id: str, event_type: str) -> List[Dict[str, Any]]:
        """
        Get all events of a specific type for a run.
        
        Args:
            run_id: The run identifier
            event_type: The type of event to filter by
            
        Returns:
            List of events of the specified type, ordered by timestamp
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        from boto3.dynamodb.conditions import Key
        
        filter_expr = Key("run_id").eq(run_id) & Key("event_type").eq(event_type)
        events = self.scan(filter_expression=filter_expr)
        
        # Sort by timestamp
        events.sort(key=lambda x: x.get('timestamp', ''))
        return events
    
    def delete_trace_events(self, run_id: str, trace_id: str) -> bool:
        """
        Delete all events for a specific trace within a run.
        
        Args:
            run_id: The run identifier
            trace_id: The trace identifier
            
        Returns:
            True if all events were successfully deleted
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        events = self.get_trace_events(run_id, trace_id)
        success = True
        
        for event in events:
            key = {"_id": event["_id"]}
            if not self.delete(key):
                success = False
        
        return success
    
    def delete_run_events(self, run_id: str) -> bool:
        """
        Delete all events for a specific run.
        
        Args:
            run_id: The run identifier
            
        Returns:
            True if all events were successfully deleted
            
        Raises:
            DatabaseError: If there's an error accessing the database
        """
        events = self.get_run_events(run_id)
        success = True
        
        for event in events:
            key = {"_id": event["_id"]}
            if not self.delete(key):
                success = False
        
        return success
