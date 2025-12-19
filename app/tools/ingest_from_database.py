"""
Ingest from database tool for NexusOne API
"""
import logging
import time
from typing import Dict, Any, Generator
from app.utils.http_client import http_client
from app.utils.mcp_handler import MCPHandler
from app.utils.config import Config

logger = logging.getLogger(__name__)


def ingest_from_database_tool(params: Dict[str, Any], request_id: Any) -> Dict[str, Any]:
    """
    Ingest data from a database connection (JDBC)
    
    MCP Tool: ingest_from_database
    NexusOne API: POST /api/dataingest/submit
    
    Expected params:
        - name (str, required): Name of the ingestion job
        - jdbc_url (str, required): Connection URL for the JDBC data source (e.g., jdbc:postgresql://host:5432/db)
        - jdbc_username (str, required): Username for JDBC connection
        - jdbc_password (str, required): Password for JDBC connection
        - jdbc_type (str, required): Ingestion method - "query" (use jdbc_query) or "table" (use jdbc_schema/jdbc_table)
        - schema_name (str, required): Target schema where data will be stored
        - table (str, required): Target table name for the data
        - mode (str, required): How query output is handled (append, overwrite, merge)
        - jdbc_query (str, required if jdbc_type="query"): SQL query to extract data via JDBC
        - jdbc_schema (str, required if jdbc_type="table"): Source schema in JDBC database
        - jdbc_table (str, required if jdbc_type="table"): Source table in JDBC database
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
        jdbc_url = params.get('jdbc_url')
        jdbc_username = params.get('jdbc_username')
        jdbc_password = params.get('jdbc_password')
        jdbc_type = params.get('jdbc_type')
        schema_name = params.get('schema_name')
        table = params.get('table')
        mode = params.get('mode')
        
        # 1. Custom Validation for Required Parameters
        # These fields are strictly required for the API to process the request
        required_fields = {
            'name': 'The ingestion job name is required.',
            'jdbc_url': 'The JDBC Connection URL (e.g., jdbc:postgresql://...) is required.',
            'jdbc_username': 'The database username is required.',
            'jdbc_password': 'The database password is required.',
            'jdbc_type': 'The JDBC type must be specified as "query" or "table".',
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
        
        # 2. Strategy-Specific Validation
        jdbc_type_lower = jdbc_type.lower().strip()
        if jdbc_type_lower == 'query':
            if not params.get('jdbc_query'):
                return MCPHandler.create_error_response(
                    -32602,
                    "Validation Error: jdbc_query is required when jdbc_type is 'query'.",
                    request_id=request_id
                )
        elif jdbc_type_lower == 'table':
            if not params.get('jdbc_schema') or not params.get('jdbc_table'):
                return MCPHandler.create_error_response(
                    -32602,
                    "Validation Error: Both jdbc_schema and jdbc_table are required when jdbc_type is 'table'.",
                    request_id=request_id
                )
        else:
            return MCPHandler.create_error_response(
                -32602,
                "Validation Error: jdbc_type must be either 'query' or 'table'.",
                request_id=request_id
            )
        
        # 3. Handle Default owner_id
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
        
        # Validate conditional requirements based on jdbc_type
        jdbc_query = params.get('jdbc_query')
        jdbc_schema = params.get('jdbc_schema', '')
        jdbc_table = params.get('jdbc_table', '')
        
        logger.info(f"Ingesting from JDBC database (type: {jdbc_type_lower}) to {schema_name}.{table}")
        
        # Prepare request data according to NexusOne API spec
        data = {
            "name": name,
            "ingesttype": "jdbc",
            "schema_name": schema_name,
            "table": table,
            "mode": mode,
            "jdbc_url": jdbc_url,
            "jdbc_username": jdbc_username,
            "jdbc_password": jdbc_password,
            "jdbc_type": jdbc_type_lower,
            "owner_id": owner_id  # Use the extracted or default owner_id
        }
        
        # Add JDBC-specific parameters based on type
        if jdbc_type_lower == 'query':
            if jdbc_query:
                data['jdbc_query'] = jdbc_query
            # Do NOT include jdbc_schema or jdbc_table when using query strategy
            # (NexusOne API expects these fields to be absent, not empty strings)
        elif jdbc_type_lower == 'table':
            if jdbc_schema:
                data['jdbc_schema'] = jdbc_schema
            if jdbc_table:
                data['jdbc_table'] = jdbc_table
            # Do NOT include jdbc_query when using table strategy
        
        # Add optional parameters (owner_id is already set above, so exclude it)
        optional_params = [
            'schedule', 'merge', 'domain', 'tags'
        ]
        for param in optional_params:
            if param in params:
                data[param] = params[param]
        
        # Call NexusOne API
        response = http_client.post(
            endpoint='/api/dataingest/submit',
            data=data
        )
        
        logger.info(f"Database ingestion job created: {response.get('job_id', 'N/A')}")
        
        # Return MCP-formatted response
        return MCPHandler.create_success_response(
            {
                "job_id": response.get('job_id'),
                "flow_url": response.get('flow_url'),
                "jdbc_type": jdbc_type,
                "schema_name": schema_name,
                "table": table,
                "message": "Database ingestion job created successfully",
                "error": response.get('error'),
                "details": response
            },
            request_id=request_id
        )
    
    except Exception as e:
        logger.error(f"Error ingesting from database: {str(e)}")
        return MCPHandler.create_error_response(
            -32603,
            f"Internal error: {str(e)}",
            request_id=request_id
        )


def ingest_from_database_tool_streaming(params: Dict[str, Any], request_id: Any) -> Generator[Dict[str, Any], None, None]:
    """
    Streaming version of ingest_from_database that monitors the job until completion
    
    MCP Tool: ingest_from_database (streaming)
    NexusOne API: POST /api/dataingest/submit
    
    Yields:
        Multiple MCP-formatted responses with progress updates
    """
    try:
        yield MCPHandler.create_success_response({
            "status": "submitting",
            "message": "Submitting database ingestion request..."
        }, request_id)

        # 1. Run the actual ingestion
        initial_result = ingest_from_database_tool(params, request_id)
        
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
            "message": f"Database ingestion job created. Monitoring progress...",
            "flow_url": result_data.get("flow_url")
        }, request_id)

        # 2. Polling loop
        from .check_job_status import check_job_status_tool
        
        status = "new"
        poll_count = 0
        max_polls = 120  # 10 minutes (DB ingests can take longer)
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
                    "message": f"Database ingestion in progress... (check {poll_count}/{max_polls})",
                    "status_message": job_info.get("status_message")
                }, request_id)
                
                # Break if job completed
                if status not in ['running', 'pending', 'new']:
                    break
            except Exception as e:
                logger.error(f"Error during polling loop in ingest_from_database: {str(e)}")
                # Continue polling
                continue

        # Final status
        yield MCPHandler.create_success_response({
            "status": "complete",
            "job_id": job_id,
            "final_status": status,
            "message": f"Database ingestion process finished: {status}",
            "details": job_info if job_info else result_data
        }, request_id)

    except GeneratorExit:
        logger.info("Database ingestion streaming cancelled by client")
        return
    except Exception as e:
        logger.error(f"Error in streaming ingest from database: {str(e)}")
        yield MCPHandler.create_error_response(
            -32603,
            f"Streaming Error: {str(e)}",
            request_id=request_id
        )

