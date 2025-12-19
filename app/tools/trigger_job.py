"""
Trigger job tool for NexusOne API
"""
import logging
from typing import Dict, Any
from app.utils.http_client import http_client
from app.utils.mcp_handler import MCPHandler

logger = logging.getLogger(__name__)


def trigger_job_tool(params: Dict[str, Any], request_id: Any) -> Dict[str, Any]:
    """
    Trigger a processing job to run immediately
    
    MCP Tool: trigger_job
    NexusOne API: POST /api/jobs/{job_id}/trigger
    
    Expected params:
        - job_id (str, required): Unique ID of the job to be triggered
    
    Returns:
        MCP-formatted response with triggered job details
    """
    try:
        # Extract parameters
        job_id = params.get('job_id')
        
        if not job_id:
            return MCPHandler.create_error_response(
                -32602,
                "Invalid params: job_id is required",
                request_id=request_id
            )
        
        logger.info(f"Triggering job: {job_id}")
        
        # Call NexusOne API
        # Endpoint: POST /api/jobs/{job_id}/trigger
        # No request body needed, just job_id in path
        # Pass data=None explicitly to ensure no body is sent
        response = http_client.post(
            endpoint=f'/api/jobs/{job_id}/trigger'
            # data parameter omitted - http_client will handle None and send no body
        )
        
        # API returns a string response (success message)
        # Handle both string and dict responses
        if isinstance(response, str):
            message = response
        elif isinstance(response, dict):
            message = response.get('message', 'Job triggered successfully')
        else:
            message = 'Job triggered successfully'
        
        logger.info(f"Job triggered successfully: {job_id}")
        
        # Return MCP-formatted response
        return MCPHandler.create_success_response(
            {
                "job_id": job_id,
                "status": "triggered",
                "message": message,
                "details": response if isinstance(response, dict) else {"response": response}
            },
            request_id=request_id
        )
    
    except Exception as e:
        logger.error(f"Error triggering job: {str(e)}")
        return MCPHandler.create_error_response(
            -32603,
            f"Internal error: {str(e)}",
            request_id=request_id
        )

