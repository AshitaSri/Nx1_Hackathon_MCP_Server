"""
Ingest from file tool for NexusOne API
"""
import logging
import time
from typing import Dict, Any, Generator
from app.utils.http_client import http_client
from app.utils.mcp_handler import MCPHandler
from app.utils.config import Config

logger = logging.getLogger(__name__)


def ingest_from_file_tool(params: Dict[str, Any], request_id: Any) -> Dict[str, Any]:
    """
    Ingest data from an uploaded file
    
    MCP Tool: ingest_from_file
    NexusOne API: POST /api/dataingest/submit
    
    Expected params:
        - name (str, required): Name of the ingestion job
        - schema_name (str, required): Target schema where data will be stored
        - table (str, required): Target table name for the data
        - mode (str, required): How query output is handled (append, overwrite, merge)
        - file_path (str, required): S3 URL to the file (e.g., s3://bucket/path/to/file)
        - file_format (str, optional): Format of the file (csv, orc, xml, parquet, xls)
        - file_read_options (dict, optional): Options for reading the file (default: {})
        - file_id (str, optional): UUID of the uploaded file (alternative to file_path)
        - schedule (str, optional): Cron expression for scheduling
        - merge (str, optional): Columns for matching when mode is merge
        - domain (str, optional): Domain for dataset in DataHub
        - tags (list, optional): Tags for dataset in DataHub
        - owner_id (str, optional): User's email ID
    
    Returns:
        MCP-formatted response with ingestion job details
    """
    try:
        # Extract parameters
        name = params.get('name')
        file_path = params.get('file_path')
        file_id = params.get('file_id')
        schema_name = params.get('schema_name')
        table = params.get('table')
        mode = params.get('mode')
        
        # 1. Custom Validation for Required Parameters
        required_fields = {
            'name': 'The ingestion job name is required.',
            'schema_name': 'The target schema name is required.',
            'table': 'The target table name is required.',
            'mode': 'The ingestion mode (append, overwrite, or merge) is required.'
        }
        
        for field, error_msg in required_fields.items():
            if not params.get(field):
                return MCPHandler.create_error_response(
                    -32602,
                    f"Validation Error: {error_msg} (Field: {field})",
                    request_id=request_id
                )
        
        # Either file_path or file_id must be provided
        if not file_path and not file_id:
            return MCPHandler.create_error_response(
                -32602,
                "Validation Error: Either file_path (S3 URL) or file_id must be provided.",
                request_id=request_id
            )
        
        # 2. Handle Default owner_id
        # Our testing shows the Airflow DAG creation fails (404) if owner_id is missing.
        owner_id = params.get('owner_id')
        if not owner_id:
            owner_id = Config.DEFAULT_OWNER_ID
            logger.info(f"Using default owner_id: {owner_id}")
        
        # Validate mode
        if mode not in ['append', 'overwrite', 'merge']:
            return MCPHandler.create_error_response(
                -32602,
                "Invalid params: mode must be one of: append, overwrite, merge",
                request_id=request_id
            )
        
        logger.info(f"Ingesting from file: {file_path or file_id} to {schema_name}.{table}")
        
        # Prepare request data according to NexusOne API spec
        data = {
            "name": name,
            "ingesttype": "file",
            "schema_name": schema_name,
            "table": table,
            "mode": mode,
            "owner_id": owner_id  # Use the extracted or default owner_id
        }
        
        # Add file_path if provided (preferred), otherwise file_id
        if file_path:
            data["file_path"] = file_path
        elif file_id:
            data["file_id"] = file_id
        
        # Add optional parameters with proper defaults
        # Note: owner_id is already set above (line 96), so exclude it from optional_params
        optional_params = {
            'file_format': 'csv',  # Default to csv as it is most common
            'file_read_options': {},  # Default to empty dict if not provided
            'schedule': None,
            'merge': None,
            'domain': "",  # Default to empty string if not provided
            'tags': None
        }
        
        for param, default_value in optional_params.items():
            if param in params:
                # Include the parameter if it's provided
                data[param] = params[param]
            elif default_value is not None and param in ['file_read_options', 'domain', 'file_format']:
                # Set defaults for fields that should always be present
                data[param] = default_value
        
        # Log the payload being sent for debugging
        logger.debug(f"Sending ingestion request with payload: {data}")
        
        # Call NexusOne API
        # Based on user's working example, endpoint is /api/dataingest/submit
        response = http_client.post(
            endpoint='/api/dataingest/submit',
            data=data
        )
        
        logger.info(f"Ingestion job created: {response.get('job_id', 'N/A')}")
        
        # Return MCP-formatted response
        return MCPHandler.create_success_response(
            {
                "job_id": response.get('job_id'),
                "flow_url": response.get('flow_url'),
                "file_path": file_path if file_path else None,
                "file_id": file_id if file_id else None,
                "schema_name": schema_name,
                "table": table,
                "message": "File ingestion job created successfully",
                "error": response.get('error'),
                "details": response
            },
            request_id=request_id
        )
    
    except Exception as e:
        logger.error(f"Error ingesting from file: {str(e)}")
        return MCPHandler.create_error_response(
            -32603,
            f"Internal error: {str(e)}",
            request_id=request_id
        )


def ingest_from_file_tool_streaming(params: Dict[str, Any], request_id: Any) -> Generator[Dict[str, Any], None, None]:
    """
    Streaming version of ingest_from_file that monitors the job until completion
    
    MCP Tool: ingest_from_file (streaming)
    NexusOne API: POST /api/dataingest/submit
    
    Yields:
        Multiple MCP-formatted responses with progress updates
    """
    try:
        yield MCPHandler.create_success_response({
            "status": "submitting",
            "message": "Submitting file ingestion request to NexusOne..."
        }, request_id)

        # 1. Run the actual ingestion
        # We call the existing tool function to avoid code duplication
        initial_result = ingest_from_file_tool(params, request_id)
        
        if "error" in initial_result:
            yield initial_result
            return

        result_data = initial_result.get("result", {})
        job_id = result_data.get("job_id")
        
        if not job_id:
            yield initial_result
            return

        yield MCPHandler.create_success_response({
            "status": "created",
            "job_id": job_id,
            "message": f"Ingestion job created successfully. Monitoring progress...",
            "flow_url": result_data.get("flow_url")
        }, request_id)

        # 2. Polling loop (Progressive Monitoring)
        from .check_job_status import check_job_status_tool
        
        status = "new"
        poll_count = 0
        max_polls = 60  # 5 minutes
        poll_interval = 5 # seconds
        
        job_info = {}
        while status in ['running', 'pending', 'new'] and poll_count < max_polls:
            time.sleep(poll_interval)
            poll_count += 1
            
            try:
                status_result = check_job_status_tool({"job_id": job_id}, request_id)
                
                # Check for MCP error response instead of just missing 'result'
                if "error" in status_result:
                    error_msg = status_result["error"].get("message", "Unknown error")
                    logger.warning(f"Status check tool returned error: {error_msg}")
                    yield MCPHandler.create_success_response({
                        "status": "progress",
                        "job_id": job_id,
                        "current_status": status, # Keep last known status
                        "message": f"Status check transiently failed: {error_msg[:50]}... Retrying..."
                    }, request_id)
                    continue

                job_info = status_result.get("result", {})
                status = job_info.get("status", "unknown")
                
                # Stream progress update
                yield MCPHandler.create_success_response({
                    "status": "progress",
                    "job_id": job_id,
                    "current_status": status,
                    "poll_count": poll_count,
                    "max_polls": max_polls,
                    "message": f"Ingestion in progress... Status: {status} (check {poll_count}/{max_polls})",
                    "status_message": job_info.get("status_message")
                }, request_id)
                
                # Break if job completed
                if status not in ['running', 'pending', 'new']:
                    break
            except Exception as e:
                logger.error(f"Error during polling loop in ingest_from_file: {str(e)}")
                # Continue polling
                continue

        # Final status
        yield MCPHandler.create_success_response({
            "status": "complete",
            "job_id": job_id,
            "final_status": status,
            "message": f"File ingestion process finished with status: {status}",
            "details": job_info if job_info else result_data
        }, request_id)

    except GeneratorExit:
        logger.info("File ingestion streaming cancelled by client")
        return
    except Exception as e:
        logger.error(f"Error in streaming ingest from file: {str(e)}")
        yield MCPHandler.create_error_response(
            -32603,
            f"Streaming Error: {str(e)}",
            request_id=request_id
        )

