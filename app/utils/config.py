"""
Configuration module for the MCP server
"""
import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


class Config:
    """Application configuration"""
    
    # NexusOne API Configuration
    NX1_API_KEY = os.getenv('NX1_API_KEY', 'your_api_key_here')
    NX1_API_BASE_URL = os.getenv('NX1_API_BASE_URL', 'https://aiapi.rapid.nx1cloud.com')
    
    # MCP Server Authentication
    MCP_SERVER_API_KEY = os.getenv('MCP_SERVER_API_KEY', 'your_mcp_server_key_here')
    
    # Server Configuration
    SERVER_HOST = os.getenv('SERVER_HOST', '0.0.0.0')
    SERVER_PORT = int(os.getenv('SERVER_PORT', '8765'))
    DEBUG = os.getenv('DEBUG', 'False').lower() == 'true'
    
    # MCP Configuration
    MCP_PROTOCOL_VERSION = "2024-11-05"
    MCP_SERVER_NAME = "nexusone-mcp-server"
    MCP_SERVER_VERSION = "1.0.0"
    
    # Default parameters
    DEFAULT_OWNER_ID = "asrivastava@nexuscognitive.com"

