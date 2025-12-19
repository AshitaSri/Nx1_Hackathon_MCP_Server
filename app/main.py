"""
Main Flask application for MCP HTTP Streamable Server
"""
import logging
from flask import Flask, request, jsonify
from flask_cors import CORS
from app.utils.config import Config
from app.utils.mcp_handler import MCPHandler
from app.utils.auth import require_api_key
from app.tools import (
    upload_file_tool,
    ingest_from_file_tool,
    ingest_from_file_tool_streaming,
    ingest_from_database_tool,
    ingest_from_database_tool_streaming,
    check_job_status_tool,
    check_job_status_tool_streaming,
    trigger_job_tool
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Create Flask app
app = Flask(__name__)
app.config.from_object(Config)

# PROFESSIONAL TOUCH: Limit request size to 16MB to prevent memory exhaustion
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

# Enable CORS
CORS(app)

# Tool registry
TOOLS = {
    'upload_file': upload_file_tool,
    'ingest_from_file': ingest_from_file_tool,
    'ingest_from_database': ingest_from_database_tool,
    'check_job_status': check_job_status_tool,
    'trigger_job': trigger_job_tool
}

# Streaming tool registry (tools that support progressive streaming)
STREAMING_TOOLS = {
    'check_job_status': check_job_status_tool_streaming,
    'ingest_from_file': ingest_from_file_tool_streaming,
    'ingest_from_database': ingest_from_database_tool_streaming
    # Add more streaming tools here as they are implemented
}


@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        "status": "healthy",
        "server": Config.MCP_SERVER_NAME,
        "version": Config.MCP_SERVER_VERSION
    })


@app.route('/mcp', methods=['POST'])
@require_api_key
def handle_mcp_request():
    """
    Main MCP HTTP Streamable endpoint
    Handles JSON-RPC 2.0 requests and routes to appropriate tools
    """
    # Handle POST requests (existing code)
    try:
        # Parse MCP request
        method, params, request_id = MCPHandler.parse_request()
        
        # Log the incoming request for debugging
        logger.info(f"Received POST request - method: {method}, params keys: {list(params.keys()) if params else None}, request_id: {request_id}")
        
        if not method:
            # Log the raw request body for debugging
            try:
                raw_body = request.get_data(as_text=True)
                logger.warning(f"Request missing method. Raw body: {raw_body[:500]}")
            except:
                pass
            return jsonify(MCPHandler.create_error_response(
                -32600,
                "Invalid Request: method is required",
                request_id=request_id
            )), 400
        
        # Handle standard MCP protocol methods
        if method == "initialize":
            # MCP protocol initialization
            logger.info("MCP client initializing connection")
            return jsonify({
                "jsonrpc": "2.0",
                "result": {
                    "protocolVersion": Config.MCP_PROTOCOL_VERSION,
                    "capabilities": {
                        "tools": {},
                        "streaming": {
                            "supported": True,
                            "endpoint": "/mcp/stream",
                            "tools": list(STREAMING_TOOLS.keys())  # List of tools that support streaming
                        }
                    },
                    "serverInfo": {
                        "name": Config.MCP_SERVER_NAME,
                        "version": Config.MCP_SERVER_VERSION
                    }
                },
                "id": request_id
            })
        
        # Handle MCP notifications (no response required, but we'll acknowledge)
        if method == "notifications/initialized":
            logger.info("MCP client initialized successfully")
            # Notifications don't require a response in JSON-RPC, but we'll return empty result
            return jsonify({
                "jsonrpc": "2.0",
                "result": {},
                "id": request_id
            })
        
        if method == "tools/list":
            # Return list of available tools - use the same format as /mcp/tools endpoint
            # We'll call the list_tools function logic inline to avoid circular import
            return jsonify({
                "jsonrpc": "2.0",
                "result": {
                    "tools": [
                        {
                            "name": "upload_file",
                            "description": "Upload a file to NexusOne API. Supports two methods: 1) Local file upload via file_path, 2) URL-based upload via source_url (public URL)",
                            "inputSchema": {
                                "type": "object",
                                "properties": {
                                    "file_path": {"type": "string", "description": "Path to local file on server (for local file upload)"},
                                    "source_url": {"type": "string", "description": "Public URL to the file (for URL-based upload)"},
                                    "name": {"type": "string", "description": "Name for the file (required when using source_url)"},
                                    "file_name": {"type": "string", "description": "Custom filename (for local file uploads)"},
                                    "metadata": {"type": "object", "description": "Additional metadata (for local file uploads)"}
                                },
                                "required": []
                            },
                            "streaming": False
                        },
                        {
                            "name": "ingest_from_file",
                            "description": "Ingest data from an uploaded file. Note: owner_id (user email) may be required by the API. Server supports progressive streaming via /mcp/stream.",
                            "inputSchema": {
                                "type": "object",
                                "properties": {
                                    "name": {"type": "string", "description": "Name of the ingestion job"},
                                    "file_path": {"type": "string", "description": "S3 URL to the file (e.g., s3://bucket/path/to/file)"},
                                    "schema_name": {"type": "string", "description": "Target schema where data will be stored"},
                                    "table": {"type": "string", "description": "Target table name for the data"},
                                    "mode": {"type": "string", "enum": ["append", "overwrite", "merge"], "description": "How query output is handled"},
                                    "file_format": {"type": "string", "description": "Format of the file (csv, orc, xml, parquet, xls)"},
                                    "owner_id": {"type": "string", "description": "User's email ID (may be required by API - e.g., 'asrivastava@nexuscognitive.com')"}
                                },
                                "required": ["name", "file_path", "schema_name", "table", "mode"]
                            },
                            "streaming": True
                        },
                        {
                            "name": "ingest_from_database",
                            "description": "Ingest data from a database connection (JDBC). Server supports progressive streaming via /mcp/stream.",
                            "inputSchema": {
                                "type": "object",
                                "properties": {
                                    "name": {"type": "string", "description": "Name of the ingestion job"},
                                    "jdbc_url": {"type": "string", "description": "JDBC connection URL (e.g., jdbc:postgresql://host:5432/db)"},
                                    "jdbc_username": {"type": "string", "description": "Username for JDBC connection"},
                                    "jdbc_password": {"type": "string", "description": "Password for JDBC connection"},
                                    "jdbc_type": {"type": "string", "enum": ["query", "table"], "description": "Ingestion method: 'query' (use jdbc_query) or 'table' (use jdbc_schema/jdbc_table)"},
                                    "schema_name": {"type": "string", "description": "Target schema where data will be stored"},
                                    "table": {"type": "string", "description": "Target table name for the data"},
                                    "mode": {"type": "string", "enum": ["append", "overwrite", "merge"], "description": "How query output is handled"},
                                    "jdbc_query": {"type": "string", "description": "SQL query to extract data (required when jdbc_type='query')"},
                                    "jdbc_schema": {"type": "string", "description": "Source schema in JDBC database (required when jdbc_type='table')"},
                                    "jdbc_table": {"type": "string", "description": "Source table in JDBC database (required when jdbc_type='table')"},
                                    "schedule": {"type": "string", "description": "Cron expression for scheduling"},
                                    "merge": {"type": "string", "description": "Columns for matching when mode is merge"},
                                    "domain": {"type": "string", "description": "Domain for dataset in DataHub"},
                                    "tags": {"type": "array", "description": "Tags for dataset in DataHub"},
                                    "owner_id": {"type": "string", "description": "User's email ID"}
                                },
                                "required": ["name", "jdbc_url", "jdbc_username", "jdbc_password", "jdbc_type", "schema_name", "table", "mode"]
                            },
                            "streaming": True
                        },
                        {
                            "name": "check_job_status",
                            "description": "Check the status of an ingestion or processing job",
                            "inputSchema": {
                                "type": "object",
                                "properties": {
                                    "job_id": {"type": "string"}
                                },
                                "required": ["job_id"]
                            },
                            "streaming": True  # Supports progressive streaming via /mcp/stream
                        },
                        {
                            "name": "trigger_job",
                            "description": "Manually trigger a specific job to run immediately",
                            "inputSchema": {
                                "type": "object",
                                "properties": {
                                    "job_id": {"type": "string"}
                                },
                                "required": ["job_id"]
                            },
                            "streaming": False
                        }
                    ]
                },
                "id": request_id
            })
        
        # Handle tools/call - standard MCP protocol for calling tools
        if method == "tools/call":
            tool_name = params.get('name') if params else None
            tool_arguments = params.get('arguments', {}) if params else {}
            
            if not tool_name:
                return jsonify(MCPHandler.create_error_response(
                    -32602,
                    "Invalid params: tool name is required in 'name' field",
                    request_id=request_id
                )), 400
            
            logger.info(f"Calling tool via tools/call: {tool_name}")
            
            # Check if tool exists
            if tool_name not in TOOLS:
                return jsonify(MCPHandler.create_error_response(
                    -32601,
                    f"Tool not found: {tool_name}. Available tools: {', '.join(TOOLS.keys())}",
                    request_id=request_id
                )), 404
            
            # Execute the tool with the provided arguments
            tool_func = TOOLS[tool_name]
            tool_result = tool_func(tool_arguments, request_id)
            
            # Extract result from MCP response format
            # tool_result is already in JSON-RPC format: {"jsonrpc": "2.0", "result": {...}, "id": ...}
            if isinstance(tool_result, dict) and 'result' in tool_result:
                # Format result for tools/call response
                result_data = tool_result.get('result', {})
                
                # Convert result to text content for MCP
                import json
                result_text = json.dumps(result_data, indent=2)
                
                return jsonify({
                    "jsonrpc": "2.0",
                    "result": {
                        "content": [
                            {
                                "type": "text",
                                "text": result_text
                            }
                        ],
                        "isError": False
                    },
                    "id": request_id
                })
            elif isinstance(tool_result, dict) and 'error' in tool_result:
                # Handle error response
                error_data = tool_result.get('error', {})
                return jsonify({
                    "jsonrpc": "2.0",
                    "result": {
                        "content": [
                            {
                                "type": "text",
                                "text": f"Error: {error_data.get('message', 'Unknown error')}"
                            }
                        ],
                        "isError": True
                    },
                    "id": request_id
                })
            else:
                # Fallback format
                import json
                return jsonify({
                    "jsonrpc": "2.0",
                    "result": {
                        "content": [
                            {
                                "type": "text",
                                "text": json.dumps(tool_result, indent=2)
                            }
                        ],
                        "isError": False
                    },
                    "id": request_id
                })
        
        # Check if method is supported (direct tool calls)
        if method not in TOOLS:
            logger.warning(f"Method not found: {method}. Available methods: {list(TOOLS.keys())}")
            return jsonify(MCPHandler.create_error_response(
                -32601,
                f"Method not found: {method}. Available methods: {', '.join(TOOLS.keys())}",
                request_id=request_id
            )), 404
        
        logger.info(f"Handling MCP request: method={method}, id={request_id}")
        
        # Execute tool
        tool_func = TOOLS[method]
        result = tool_func(params or {}, request_id)
        
        return jsonify(result)
    
    except Exception as e:
        logger.error(f"Error handling MCP request: {str(e)}")
        return jsonify(MCPHandler.create_error_response(
            -32603,
            f"Internal error: {str(e)}",
            request_id=None
        )), 500


@app.route('/mcp/stream', methods=['POST'])
@require_api_key
def handle_mcp_stream_request():
    """
    MCP HTTP Streamable endpoint for streaming responses
    Returns NDJSON (newline-delimited JSON) stream
    """
    try:
        # Parse MCP request
        method, params, request_id = MCPHandler.parse_request()
        
        if not method:
            error_response = MCPHandler.create_error_response(
                -32600,
                "Invalid Request: method is required",
                request_id=request_id
            )
            return MCPHandler.handle_streaming_response(lambda: [error_response])
        
        # Check if method is supported
        if method not in TOOLS:
            error_response = MCPHandler.create_error_response(
                -32601,
                f"Method not found: {method}",
                request_id=request_id
            )
            return MCPHandler.handle_streaming_response(lambda: [error_response])
        
        logger.info(f"Handling MCP stream request: method={method}, id={request_id}")
        
        # Check if tool has a streaming version
        if method in STREAMING_TOOLS:
            logger.info(f"Using streaming version for {method}")
            streaming_tool_func = STREAMING_TOOLS[method]
            # Streaming tools return generators directly
            return MCPHandler.handle_streaming_response(
                lambda: streaming_tool_func(params or {}, request_id)
            )
        else:
            # Fallback to regular tool (wrapped in generator)
            tool_func = TOOLS[method]
            result = tool_func(params or {}, request_id)
            
            def result_generator():
                yield result
            
            return MCPHandler.handle_streaming_response(result_generator)
    
    except Exception as e:
        logger.error(f"Error handling MCP stream request: {str(e)}")
        error_response = MCPHandler.create_error_response(
            -32603,
            f"Internal error: {str(e)}",
            request_id=None
        )
        return MCPHandler.handle_streaming_response(lambda: [error_response])


@app.route('/mcp/tools', methods=['GET'])
def list_tools():
    """
    List available MCP tools
    """
    tools_info = [
        {
            "name": "upload_file",
            "description": "Upload a file to NexusOne API. Supports two methods: 1) Local file upload via file_path, 2) URL-based upload via source_url (public URL)",
            "parameters": {
                "file_path": {"type": "string", "required": False, "description": "Path to local file on server (for local file upload). Either file_path or source_url must be provided."},
                "source_url": {"type": "string", "required": False, "description": "Public URL to the file (for URL-based upload). Either file_path or source_url must be provided."},
                "name": {"type": "string", "required": False, "description": "Name for the file (required when using source_url)"},
                "file_name": {"type": "string", "required": False, "description": "Custom filename (for local file uploads)"},
                "metadata": {"type": "object", "required": False, "description": "Additional metadata (for local file uploads)"}
            }
        },
        {
            "name": "ingest_from_file",
            "description": "Ingest data from an uploaded file",
            "parameters": {
                "name": {"type": "string", "required": True, "description": "Name of the ingestion job"},
                "schema_name": {"type": "string", "required": True, "description": "Target schema where data will be stored"},
                "table": {"type": "string", "required": True, "description": "Target table name for the data"},
                "mode": {"type": "string", "required": True, "description": "How query output is handled (append, overwrite, merge)"},
                "file_path": {"type": "string", "required": False, "description": "S3 URL to the file (e.g., s3://bucket/path/to/file). Either file_path or file_id must be provided."},
                "file_id": {"type": "string", "required": False, "description": "UUID of the uploaded file. Either file_path or file_id must be provided."},
                "file_format": {"type": "string", "required": False, "description": "Format of the file (csv, orc, xml, parquet, xls)"},
                "file_read_options": {"type": "object", "required": False, "description": "Options for reading the file (default: {})"},
                "schedule": {"type": "string", "required": False, "description": "Cron expression for scheduling"},
                "merge": {"type": "string", "required": False, "description": "Columns for matching when mode is merge"},
                "domain": {"type": "string", "required": False, "description": "Domain for dataset in DataHub"},
                "tags": {"type": "array", "required": False, "description": "Tags for dataset in DataHub"},
                "owner_id": {"type": "string", "required": False, "description": "User's email ID"}
            }
        },
        {
            "name": "ingest_from_database",
            "description": "Ingest data from a database connection (JDBC). jdbc_type must be 'query' (requires jdbc_query) or 'table' (requires jdbc_schema and jdbc_table)",
            "parameters": {
                "name": {"type": "string", "required": True, "description": "Name of the ingestion job"},
                "jdbc_url": {"type": "string", "required": True, "description": "JDBC connection URL (e.g., jdbc:postgresql://host:5432/db)"},
                "jdbc_username": {"type": "string", "required": True, "description": "Username for JDBC connection"},
                "jdbc_password": {"type": "string", "required": True, "description": "Password for JDBC connection"},
                "jdbc_type": {"type": "string", "required": True, "description": "Ingestion method: 'query' (use jdbc_query) or 'table' (use jdbc_schema/jdbc_table)"},
                "schema_name": {"type": "string", "required": True, "description": "Target schema where data will be stored"},
                "table": {"type": "string", "required": True, "description": "Target table name for the data"},
                "mode": {"type": "string", "required": True, "description": "How query output is handled (append, overwrite, merge)"},
                "jdbc_query": {"type": "string", "required": False, "description": "SQL query to extract data (required when jdbc_type='query')"},
                "jdbc_schema": {"type": "string", "required": False, "description": "Source schema in JDBC database (required when jdbc_type='table')"},
                "jdbc_table": {"type": "string", "required": False, "description": "Source table in JDBC database (required when jdbc_type='table')"},
                "schedule": {"type": "string", "required": False, "description": "Cron expression for scheduling"},
                "merge": {"type": "string", "required": False, "description": "Columns for matching when mode is merge"},
                "domain": {"type": "string", "required": False, "description": "Domain for dataset in DataHub"},
                "tags": {"type": "array", "required": False, "description": "Tags for dataset in DataHub"},
                "owner_id": {"type": "string", "required": False, "description": "User's email ID"}
            }
        },
        {
            "name": "check_job_status",
            "description": "Check the status of an ingestion or processing job",
            "parameters": {
                "job_id": {"type": "string", "required": True, "description": "ID of the job to check"}
            }
        },
        {
            "name": "trigger_job",
            "description": "Manually trigger a specific job to run immediately",
            "parameters": {
                "job_id": {"type": "string", "required": True, "description": "Unique ID of the job to be triggered"}
            }
        }
    ]
    
    return jsonify({
        "jsonrpc": "2.0",
        "result": {
            "tools": tools_info,
            "protocol_version": Config.MCP_PROTOCOL_VERSION
        },
        "id": None
    })


if __name__ == '__main__':
    logger.info(f"Starting {Config.MCP_SERVER_NAME} v{Config.MCP_SERVER_VERSION}")
    logger.info(f"Server running on {Config.SERVER_HOST}:{Config.SERVER_PORT}")
    app.run(
        host=Config.SERVER_HOST,
        port=Config.SERVER_PORT,
        debug=Config.DEBUG
    )

