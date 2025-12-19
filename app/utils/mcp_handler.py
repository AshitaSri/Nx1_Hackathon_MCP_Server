"""
MCP (Model Context Protocol) handler utilities
Handles JSON-RPC 2.0 protocol and MCP envelope formatting
"""
import logging
from typing import Dict, Any, Optional, Callable, Tuple
from flask import request, jsonify, Response, stream_with_context
import json

logger = logging.getLogger(__name__)


class MCPHandler:
    """Handler for MCP JSON-RPC 2.0 protocol"""
    
    @staticmethod
    def create_success_response(result: Any, request_id: Optional[Any] = None) -> Dict[str, Any]:
        """
        Create a successful MCP JSON-RPC 2.0 response
        
        Args:
            result: The result data
            request_id: The request ID from the original request
            
        Returns:
            MCP-formatted response dictionary
        """
        response = {
            "jsonrpc": "2.0",
            "result": result,
            "id": request_id
        }
        return response
    
    @staticmethod
    def create_error_response(error_code: int, error_message: str, 
                              error_data: Optional[Any] = None,
                              request_id: Optional[Any] = None) -> Dict[str, Any]:
        """
        Create an error MCP JSON-RPC 2.0 response
        
        Args:
            error_code: Error code (standard JSON-RPC codes or custom)
            error_message: Error message
            error_data: Additional error data
            request_id: The request ID from the original request
            
        Returns:
            MCP-formatted error response dictionary
        """
        error = {
            "code": error_code,
            "message": error_message
        }
        if error_data:
            error["data"] = error_data
        
        response = {
            "jsonrpc": "2.0",
            "error": error,
            "id": request_id
        }
        return response
    
    @staticmethod
    def parse_request() -> Tuple[Optional[str], Optional[Dict[str, Any]], Optional[Any]]:
        """
        Parse incoming MCP JSON-RPC 2.0 request
        
        Returns:
            Tuple of (method, params, request_id)
        """
        try:
            data = request.get_json()
            if not data:
                return None, None, None
            
            method = data.get('method')
            params = data.get('params', {})
            request_id = data.get('id')
            
            return method, params, request_id
        except Exception as e:
            logger.error(f"Error parsing request: {str(e)}")
            return None, None, None
    
    @staticmethod
    def handle_streaming_response(result_generator: Callable):
        """
        Handle streaming response for MCP HTTP Streamable server
        Includes client disconnect detection (Stream Cancellation)
        """
        def generate():
            try:
                # Call the generator function to get the actual generator
                generator = result_generator() if callable(result_generator) else result_generator
                for chunk in generator:
                    try:
                        yield json.dumps(chunk) + "\n"
                    except (GeneratorExit, Exception) as e:
                        # Client disconnected or connection was closed
                        logger.info("Client disconnected, stopping stream cancellation.")
                        # Propagate GeneratorExit to the tool generator to stop its internal loops (like polling)
                        if hasattr(generator, 'close'):
                            generator.close()
                        return
            except Exception as e:
                logger.error(f"Error in streaming response: {str(e)}")
                try:
                    error_chunk = MCPHandler.create_error_response(
                        -32603,
                        "Internal error during streaming",
                        str(e)
                    )
                    yield json.dumps(error_chunk) + "\n"
                except:
                    # Even this might fail if client is gone
                    pass
        
        return Response(
            stream_with_context(generate()),
            mimetype='application/x-ndjson',
            headers={
                'X-Accel-Buffering': 'no',  # Disable nginx buffering
                'Cache-Control': 'no-cache'
            }
        )

