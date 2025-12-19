"""
Authentication utilities for the MCP server
"""
import logging
from functools import wraps
from flask import request, jsonify
from app.utils.config import Config

logger = logging.getLogger(__name__)


def get_api_key_from_request():
    """
    Extract API key from request headers
    Supports multiple header formats:
    - Authorization-PSK: <key> (NexusOne format)
    - Authorization: Bearer <key>
    - X-API-Key: <key>
    - API-Key: <key>
    """
    # Try Authorization-PSK header first (NexusOne format)
    api_key = request.headers.get('Authorization-PSK')
    if api_key:
        return api_key
    
    # Try Authorization header with Bearer
    auth_header = request.headers.get('Authorization', '')
    if auth_header.startswith('Bearer '):
        return auth_header.replace('Bearer ', '')
    
    # Try X-API-Key header
    api_key = request.headers.get('X-API-Key')
    if api_key:
        return api_key
    
    # Try API-Key header
    api_key = request.headers.get('API-Key')
    if api_key:
        return api_key
    
    return None


def require_api_key(f):
    """
    Decorator to require API key authentication
    Validates the client's API key against MCP_SERVER_API_KEY from config
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        api_key = get_api_key_from_request()
        expected_key = Config.MCP_SERVER_API_KEY
        
        # Validate: key must be provided and match the configured key
        if not api_key:
            logger.warning("Unauthorized access attempt - missing API key")
            return jsonify({
                "jsonrpc": "2.0",
                "error": {
                    "code": -32001,
                    "message": "Unauthorized: API key required"
                },
                "id": None
            }), 401
        
        # Validate: key must match the configured MCP server key
        if api_key != expected_key or expected_key == 'your_mcp_server_key_here':
            logger.warning(f"Unauthorized access attempt - invalid API key (provided: {api_key[:10]}...)")
            return jsonify({
                "jsonrpc": "2.0",
                "error": {
                    "code": -32001,
                    "message": "Unauthorized: Invalid API key"
                },
                "id": None
            }), 401
        
        logger.debug("API key validated successfully")
        return f(*args, **kwargs)
    return decorated_function

