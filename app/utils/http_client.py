"""
HTTP client wrapper for NexusOne API calls
"""
import logging
import requests
from typing import Dict, Any, Optional
from app.utils.config import Config

logger = logging.getLogger(__name__)


class NexusOneHTTPClient:
    """HTTP client for making requests to NexusOne API"""
    
    def __init__(self):
        self.base_url = Config.NX1_API_BASE_URL
        self.api_key = Config.NX1_API_KEY
        
        # Validate NexusOne API key is configured
        if not self.api_key or self.api_key == 'your_api_key_here':
            logger.warning("NexusOne API key not configured or using placeholder")
            raise ValueError(
                "NX1_API_KEY must be set in .env file. "
                "Please set a valid NexusOne API key."
            )
    
    def _get_headers(self, additional_headers: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        """Get default headers with API key"""
        # Validate API key before using it
        if not self.api_key or self.api_key == 'your_api_key_here':
            raise ValueError("NexusOne API key is not configured or invalid")
        
        headers = {
            'Authorization-PSK': self.api_key,
            'Content-Type': 'application/json'
        }
        if additional_headers:
            headers.update(additional_headers)
        return headers
    
    def post(self, endpoint: str, data: Optional[Dict[str, Any]] = None, 
             files: Optional[Dict[str, Any]] = None, 
             additional_headers: Optional[Dict[str, str]] = None,
             timeout: Optional[int] = None) -> Dict[str, Any]:
        """
        Make a POST request to NexusOne API
        
        Args:
            endpoint: API endpoint (e.g., '/upload')
            data: JSON data to send
            files: Files to upload (multipart/form-data)
            additional_headers: Additional headers to include
            timeout: Request timeout in seconds (default: 180 for ingestion, 120 for uploads, 30 for others)
            
        Returns:
            Response JSON as dictionary
        """
        url = f"{self.base_url}{endpoint}"
        headers = self._get_headers(additional_headers)
        
        # If files are present, remove Content-Type to let requests set it
        if files:
            headers.pop('Content-Type', None)
        
        # Set timeout based on endpoint type
        if timeout is None:
            if '/dataingest' in endpoint:
                timeout = 180  # 3 minutes for ingestion (API takes ~1 minute, add buffer)
            elif '/files' in endpoint or files:
                timeout = 120  # 2 minutes for file uploads
            else:
                timeout = 30  # 30 seconds for other endpoints
        
        try:
            logger.info(f"Making POST request to {url} (timeout: {timeout}s)")
            if data and not files:
                logger.info(f"Request payload: {data}")  # Changed from debug to info for visibility
            
            response = requests.post(
                url,
                headers=headers,
                json=data if not files else None,
                data=data if files else None,
                files=files,
                timeout=timeout
            )
            
            response.raise_for_status()
            
            # Try to parse as JSON, but handle string responses
            try:
                return response.json()
            except ValueError:
                # If response is not JSON (e.g., plain string), return as text
                return response.text
            
        except requests.exceptions.Timeout as e:
            error_msg = f"Request timeout after {timeout}s for {url}"
            logger.error(error_msg)
            if '/dataingest' in endpoint:
                logger.error("Ingestion requests typically take ~60 seconds. Check network connectivity or increase timeout.")
            raise requests.exceptions.RequestException(error_msg) from e
        except requests.exceptions.HTTPError as e:
            # Provide more details for HTTP errors
            if hasattr(e.response, 'status_code'):
                error_msg = f"HTTP {e.response.status_code} error for {url}"
                if e.response.status_code == 404:
                    error_msg += f": Endpoint not found. Please verify the endpoint path."
                elif e.response.status_code == 405:
                    error_msg += f": Method not allowed. Check if the endpoint supports POST method."
                elif e.response.status_code == 422:
                    error_msg += f": Validation error. Check request parameters."
                
                # Log full response details for debugging
                try:
                    error_detail = e.response.json()
                    logger.error(f"{error_msg}. Response: {error_detail}")
                    # Log request details for debugging
                    logger.error(f"Request URL: {url}")
                    logger.error(f"Request payload: {data}")
                    logger.error(f"Request headers: {headers}")
                except:
                    logger.error(f"{error_msg}. Response text: {e.response.text[:500]}")
                    logger.error(f"Request URL: {url}")
                    logger.error(f"Request payload: {data}")
                
                raise requests.exceptions.RequestException(error_msg) from e
            else:
                logger.error(f"HTTP error: {str(e)}")
                raise
        except requests.exceptions.RequestException as e:
            logger.error(f"Request failed: {str(e)}")
            raise
    
    def get(self, endpoint: str, params: Optional[Dict[str, Any]] = None,
            additional_headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        """
        Make a GET request to NexusOne API
        
        Args:
            endpoint: API endpoint (e.g., '/jobs/123')
            params: Query parameters
            additional_headers: Additional headers to include
            
        Returns:
            Response JSON as dictionary
        """
        url = f"{self.base_url}{endpoint}"
        headers = self._get_headers(additional_headers)
        
        try:
            logger.info(f"Making GET request to {url}")
            response = requests.get(
                url,
                headers=headers,
                params=params,
                timeout=60  # Increased from 30 to 60 for better streaming stability
            )
            response.raise_for_status()
            
            # Try to parse as JSON, but handle string responses
            try:
                return response.json()
            except ValueError:
                # If response is not JSON (e.g., plain string), return as text
                return response.text
        except requests.exceptions.RequestException as e:
            logger.error(f"Request failed: {str(e)}")
            raise


# Global instance
http_client = NexusOneHTTPClient()

