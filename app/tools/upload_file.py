"""
Upload file tool for NexusOne API
"""
import logging
import os
from typing import Dict, Any
from app.utils.http_client import http_client
from app.utils.mcp_handler import MCPHandler

logger = logging.getLogger(__name__)


def upload_file_tool(params: Dict[str, Any], request_id: Any) -> Dict[str, Any]:
    """
    Upload a file to NexusOne API
    
    Supports two methods:
    1. Local file upload: Provide file_path (path to file on server)
    2. URL-based upload: Provide source_url (public URL to file)
    
    MCP Tool: upload_file
    NexusOne API: 
        - POST /api/files/file (for local files)
        - POST /api/files/url (for URL-based uploads)
    
    Expected params:
        - file_path (str, optional): Path to the local file to upload
        - source_url (str, optional): Public URL to the file to upload
        - name (str, required for URL uploads): Name for the file
        - file_name (str, optional): Custom filename (for local file uploads)
        - metadata (dict, optional): Additional metadata (for local file uploads)
    
    Note: Either file_path OR source_url must be provided, not both.
    
    Returns:
        MCP-formatted response with upload result
    """
    try:
        # Extract parameters
        file_path = params.get('file_path')
        source_url = params.get('source_url')
        file_name = params.get('file_name')
        name = params.get('name')
        metadata = params.get('metadata', {})
        
        # Validate: must provide either file_path or source_url, not both
        if file_path and source_url:
            return MCPHandler.create_error_response(
                -32602,
                "Invalid params: Provide either file_path (local file) OR source_url (public URL), not both",
                request_id=request_id
            )
        
        if not file_path and not source_url:
            return MCPHandler.create_error_response(
                -32602,
                "Invalid params: Either file_path (local file) or source_url (public URL) is required",
                request_id=request_id
            )
        
        # Handle URL-based upload
        if source_url:
            if not name:
                return MCPHandler.create_error_response(
                    -32602,
                    "Invalid params: 'name' is required when using source_url",
                    request_id=request_id
                )
            
            logger.info(f"Uploading file from URL: {source_url}")
            
            # Call NexusOne API for URL-based upload
            data = {
                "name": name,
                "source_url": source_url
            }
            
            try:
                response = http_client.post(
                    endpoint='/api/files/url',
                    data=data
                )
            except Exception as e:
                # Provide more helpful error message for URL uploads
                error_msg = str(e)
                if '500' in error_msg or 'Error uploading file' in error_msg:
                    logger.error(f"Failed to upload file from URL. The URL might be inaccessible or invalid: {source_url}")
                    return MCPHandler.create_error_response(
                        -32603,
                        f"Failed to upload file from URL: {source_url}. The URL might be inaccessible, invalid, or the file might not exist. Please verify the URL is publicly accessible and points to a valid file.",
                        request_id=request_id
                    )
                raise
            
            logger.info(f"File uploaded successfully from URL: {response.get('id', 'N/A')}")
            
            # Extract fields from NexusOne API response
            file_id = response.get('id')
            file_path_s3 = response.get('s3_url')
            response_name = response.get('name', name)
            
            # Fix: If s3_url is null or missing, construct it manually from bucket_name and id
            if not file_path_s3 and file_id and response.get('bucket_name'):
                bucket = response.get('bucket_name')
                file_path_s3 = f"s3://{bucket}/{file_id}"
                logger.info(f"Constructed S3 URL manually: {file_path_s3}")
            
            # Return MCP-formatted response
            return MCPHandler.create_success_response(
                {
                    "file_id": file_id,
                    "file_path": file_path_s3,  # S3 URL - use this in ingest_from_file
                    "file_name": response_name,
                    "source_url": source_url,
                    "bucket_name": response.get('bucket_name'),
                    "size": response.get('size'),
                    "owner_id": response.get('owner_id'),
                    "status": "uploaded",
                    "message": "File uploaded successfully from URL",
                    "details": response
                },
                request_id=request_id
            )
        
        # Handle local file upload
        else:
            # Check if file exists
            if not os.path.exists(file_path):
                return MCPHandler.create_error_response(
                    -32602,
                    f"File not found: {file_path}",
                    request_id=request_id
                )
            
            # Prepare file for upload
            file_name = file_name or os.path.basename(file_path)
            
            logger.info(f"Uploading local file: {file_path}")
            
            # Open and upload file
            with open(file_path, 'rb') as f:
                files = {
                    'file': (file_name, f, 'application/octet-stream')
                }
                data = {}
                if metadata:
                    data['metadata'] = metadata
                
                # Call NexusOne API for local file upload
                response = http_client.post(
                    endpoint='/api/files/file',
                    data=data,
                    files=files
                )
            
            logger.info(f"File uploaded successfully: {response.get('id', 'N/A')}")
            
            # Extract fields from NexusOne API response
            file_id = response.get('id')
            file_path_s3 = response.get('s3_url')
            
            # Fix: If s3_url is null or missing, construct it manually from bucket_name and id
            if not file_path_s3 and file_id and response.get('bucket_name'):
                bucket = response.get('bucket_name')
                file_path_s3 = f"s3://{bucket}/{file_id}"
                logger.info(f"Constructed S3 URL manually: {file_path_s3}")
            
            # Log the full response for debugging
            logger.debug(f"NexusOne upload response: {response}")
            
            if not file_id:
                logger.warning("NexusOne API did not return 'id' in response")
            
            # Return MCP-formatted response
            return MCPHandler.create_success_response(
                {
                    "file_id": file_id,  # UUID from 'id' field
                    "file_path": file_path_s3,  # S3 URL from 's3_url' field - use this in ingest_from_file
                    "file_name": file_name,
                    "bucket_name": response.get('bucket_name'),
                    "size": response.get('size'),
                    "owner_id": response.get('owner_id'),
                    "status": "uploaded",
                    "message": "File uploaded successfully",
                    "details": response  # Full response for debugging
                },
                request_id=request_id
            )
    
    except Exception as e:
        logger.error(f"Error uploading file: {str(e)}")
        return MCPHandler.create_error_response(
            -32603,
            f"Internal error: {str(e)}",
            request_id=request_id
        )

