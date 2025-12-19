"""
Check job status tool for NexusOne API
"""
import logging
import time
from typing import Dict, Any, Generator
from app.utils.http_client import http_client
from app.utils.mcp_handler import MCPHandler

logger = logging.getLogger(__name__)


def check_job_status_tool(params: Dict[str, Any], request_id: Any) -> Dict[str, Any]:
    """
    Check the status of an ingestion or processing job
    
    MCP Tool: check_job_status
    NexusOne API: GET /api/jobs/{job_id}
    
    Expected params:
        - job_id (str, required): Unique ID of the job to be retrieved
    
    Returns:
        MCP-formatted response with job details (JobModel)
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
        
        logger.info(f"Checking job status: {job_id}")
        
        # Call NexusOne API
        # Endpoint: GET /api/jobs/{job_id}
        # Returns JobModel with all job details
        response = http_client.get(
            endpoint=f'/api/jobs/{job_id}'
        )
        
        logger.info(f"Job status retrieved: {response.get('status', 'N/A')}")
        
        # Return MCP-formatted response with JobModel fields
        return MCPHandler.create_success_response(
            {
                "job_id": response.get('id', job_id),
                "owner_id": response.get('owner_id'),
                "job_type": response.get('job_type'),
                "job_name": response.get('job_name'),
                "source": response.get('source'),
                "destination": response.get('destination'),
                "schedule": response.get('schedule'),
                "properties_json": response.get('properties_json'),
                "status": response.get('status'),
                "status_message": response.get('status_message'),
                "created_at": response.get('created_at'),
                "last_started_at": response.get('last_started_at'),
                "last_completed_at": response.get('last_completed_at'),
                "last_failed_at": response.get('last_failed_at'),
                "is_deleted": response.get('is_deleted', False),
                "deleted_at": response.get('deleted_at'),
                "details": response  # Full JobModel response
            },
            request_id=request_id
        )
    
    except Exception as e:
        logger.error(f"Error checking job status: {str(e)}")
        return MCPHandler.create_error_response(
            -32603,
            f"Internal error: {str(e)}",
            request_id=request_id
        )


def check_job_status_tool_streaming(params: Dict[str, Any], request_id: Any) -> Generator[Dict[str, Any], None, None]:
    """
    Streaming version of check_job_status that polls until completion
    
    MCP Tool: check_job_status (streaming)
    NexusOne API: GET /api/jobs/{job_id}
    
    Expected params:
        - job_id (str, required): Unique ID of the job to be retrieved
    
    Yields:
        Multiple MCP-formatted responses with progress updates
    """
    try:
        # Extract parameters
        job_id = params.get('job_id')
        if not job_id:
            yield MCPHandler.create_error_response(
                -32602,
                "Invalid params: job_id is required",
                request_id=request_id
            )
            return
        
        logger.info(f"Starting streaming job status check: {job_id}")
        
        # Initial status check
        yield MCPHandler.create_success_response({
            "status": "checking",
            "job_id": job_id,
            "message": "Fetching job status..."
        }, request_id)
        
        # Get initial status
        try:
            response = http_client.get(endpoint=f'/api/jobs/{job_id}')
            status = response.get('status', 'unknown')
            
            logger.info(f"Initial job status: {status}")
            
            # If job is running or pending, poll until complete
            if status in ['running', 'pending', 'new']:
                yield MCPHandler.create_success_response({
                    "status": "polling",
                    "job_id": job_id,
                    "current_status": status,
                    "message": f"Job is {status}, monitoring progress..."
                }, request_id)
                
                max_polls = 60  # 5 minutes (60 polls * 5 seconds)
                poll_count = 0
                poll_interval = 5  # seconds between polls
                
                while status in ['running', 'pending', 'new'] and poll_count < max_polls:
                    time.sleep(poll_interval)
                    poll_count += 1
                    
                    try:
                        response = http_client.get(endpoint=f'/api/jobs/{job_id}')
                        status = response.get('status', 'unknown')
                        
                        logger.info(f"Poll {poll_count}/{max_polls}: Status = {status}")
                        
                        # Stream progress update
                        yield MCPHandler.create_success_response({
                            "status": "progress",
                            "job_id": job_id,
                            "current_status": status,
                            "poll_count": poll_count,
                            "max_polls": max_polls,
                            "message": f"Still {status}... (check {poll_count}/{max_polls})",
                            "job_details": {
                                "job_name": response.get('job_name'),
                                "status_message": response.get('status_message'),
                                "last_started_at": response.get('last_started_at'),
                                "last_completed_at": response.get('last_completed_at'),
                                "last_failed_at": response.get('last_failed_at')
                            }
                        }, request_id)
                        
                    except Exception as poll_error:
                        logger.error(f"Transient error during status poll: {str(poll_error)}")
                        # Don't change 'status' here, just notify about the transient error
                        yield MCPHandler.create_success_response({
                            "status": "progress",
                            "job_id": job_id,
                            "current_status": status, # Keep last known status
                            "poll_count": poll_count,
                            "message": f"Status check delayed (timeout/error)... Retrying... ({str(poll_error)[:50]})"
                        }, request_id)
                        continue

                    # Break if job completed
                    if status not in ['running', 'pending', 'new']:
                        break
                
                # Check if we hit max polls
                if poll_count >= max_polls and status in ['running', 'pending', 'new']:
                    yield MCPHandler.create_success_response({
                        "status": "timeout",
                        "job_id": job_id,
                        "current_status": status,
                        "message": f"Reached maximum polling attempts ({max_polls}). Job is still {status}."
                    }, request_id)
            
            # Final status (whether completed or still running)
            yield MCPHandler.create_success_response({
                "status": "complete",
                "job_id": job_id,
                "final_status": status,
                "message": f"Job status check complete. Final status: {status}",
                "job_details": {
                    "job_id": response.get('id', job_id),
                    "owner_id": response.get('owner_id'),
                    "job_type": response.get('job_type'),
                    "job_name": response.get('job_name'),
                    "source": response.get('source'),
                    "destination": response.get('destination'),
                    "schedule": response.get('schedule'),
                    "properties_json": response.get('properties_json'),
                    "status": response.get('status'),
                    "status_message": response.get('status_message'),
                    "created_at": response.get('created_at'),
                    "last_started_at": response.get('last_started_at'),
                    "last_completed_at": response.get('last_completed_at'),
                    "last_failed_at": response.get('last_failed_at'),
                    "is_deleted": response.get('is_deleted', False),
                    "deleted_at": response.get('deleted_at'),
                    "details": response
                }
            }, request_id)
            
        except Exception as e:
            logger.error(f"Error fetching job status: {str(e)}")
            yield MCPHandler.create_error_response(
                -32603,
                f"Internal error: {str(e)}",
                request_id=request_id
            )
    
    except GeneratorExit:
        logger.info(f"Streaming cancelled by client for job: {job_id}")
        return
    except Exception as e:
        logger.error(f"Error in streaming job status check: {str(e)}")
        yield MCPHandler.create_error_response(
            -32603,
            f"Internal error: {str(e)}",
            request_id=request_id
        )

