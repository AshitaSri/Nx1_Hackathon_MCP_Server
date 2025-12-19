#!/usr/bin/env python3
"""
Entry point for running the MCP HTTP Streamable Server
"""
from app.main import app
from app.utils.config import Config
import logging

if __name__ == '__main__':
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    logger = logging.getLogger(__name__)
    
    logger.info(f"Starting {Config.MCP_SERVER_NAME} v{Config.MCP_SERVER_VERSION}")
    logger.info(f"Server running on {Config.SERVER_HOST}:{Config.SERVER_PORT}")
    logger.info(f"NexusOne API: {Config.NX1_API_BASE_URL}")
    
    app.run(
        host=Config.SERVER_HOST,
        port=Config.SERVER_PORT,
        debug=Config.DEBUG
    )

