#!/usr/bin/env python3
"""
Simple MCP client for testing the MCP HTTP Streamable Server
"""
import requests
import json
import sys
from typing import Dict, Any, Optional

# Configuration
MCP_SERVER_URL = "http://localhost:8765/mcp"
# This should match MCP_SERVER_API_KEY in your .env file
API_KEY = "your_mcp_server_key_here"  # Replace with your MCP server API key


def call_mcp_tool(method: str, params: Dict[str, Any], request_id: int = 1) -> Dict[str, Any]:
    """
    Call an MCP tool
    
    Args:
        method: MCP tool method name
        params: Parameters for the tool
        request_id: Request ID for JSON-RPC
        
    Returns:
        Response from the MCP server
    """
    headers = {
        'Content-Type': 'application/json',
        'Authorization-PSK': API_KEY
    }
    
    payload = {
        "jsonrpc": "2.0",
        "method": method,
        "params": params,
        "id": request_id
    }
    
    try:
        print(f"\n{'='*60}")
        print(f"Calling MCP tool: {method}")
        print(f"Parameters: {json.dumps(params, indent=2)}")
        print(f"{'='*60}\n")
        
        response = requests.post(
            MCP_SERVER_URL,
            headers=headers,
            json=payload,
            timeout=30
        )
        
        response.raise_for_status()
        result = response.json()
        
        print(f"Response:")
        print(json.dumps(result, indent=2))
        print(f"\n{'='*60}\n")
        
        return result
    
    except requests.exceptions.RequestException as e:
        print(f"Error calling MCP tool: {str(e)}")
        if hasattr(e.response, 'text'):
            print(f"Response: {e.response.text}")
        return {}


def test_upload_file(file_path: str):
    """Test upload_file tool"""
    params = {
        "file_path": file_path,
        "file_name": None,  # Optional
        "metadata": {}  # Optional
    }
    return call_mcp_tool("upload_file", params)


def test_ingest_from_file(file_id: str):
    """Test ingest_from_file tool"""
    params = {
        "file_id": file_id,
        "ingestion_config": {}  # Optional
    }
    return call_mcp_tool("ingest_from_file", params)


def test_ingest_from_database(connection_string: str, query: str, database_type: str = "postgresql"):
    """Test ingest_from_database tool"""
    params = {
        "connection_string": connection_string,
        "query": query,
        "database_type": database_type,
        "ingestion_config": {}  # Optional
    }
    return call_mcp_tool("ingest_from_database", params)


def test_check_job_status(job_id: str):
    """Test check_job_status tool"""
    params = {
        "job_id": job_id
    }
    return call_mcp_tool("check_job_status", params)


def test_trigger_job(job_type: str, job_config: Dict[str, Any], job_id: Optional[str] = None):
    """Test trigger_job tool"""
    params = {
        "job_type": job_type,
        "job_config": job_config
    }
    if job_id:
        params["job_id"] = job_id
    return call_mcp_tool("trigger_job", params)


def list_tools():
    """List available tools"""
    try:
        response = requests.get("http://localhost:8765/mcp/tools")
        response.raise_for_status()
        result = response.json()
        print("\nAvailable Tools:")
        print(json.dumps(result, indent=2))
        return result
    except Exception as e:
        print(f"Error listing tools: {str(e)}")
        return {}


def main():
    """Main test function"""
    print("MCP HTTP Streamable Server - Test Client")
    print("=" * 60)
    
    # Check server health
    try:
        response = requests.get("http://localhost:8765/health", timeout=5)
        if response.status_code == 200:
            print("✓ Server is healthy")
            print(f"  {response.json()}")
        else:
            print("✗ Server health check failed")
            return
    except Exception as e:
        print(f"✗ Cannot connect to server: {str(e)}")
        print("  Make sure the server is running: python run.py")
        return
    
    # List available tools
    print("\n" + "=" * 60)
    list_tools()
    
    # Example test cases (uncomment and modify as needed)
    print("\n" + "=" * 60)
    print("Example Test Cases")
    print("=" * 60)
    print("\nTo test a tool, uncomment the corresponding function call below:")
    print("\n# Example 1: Upload a file")
    print("# test_upload_file('/path/to/your/file.txt')")
    print("\n# Example 2: Ingest from file")
    print("# test_ingest_from_file('file_id_here')")
    print("\n# Example 3: Check job status")
    print("# test_check_job_status('job_id_here')")
    print("\n# Example 4: Trigger a job")
    print("# test_trigger_job('processing', {'param': 'value'})")
    
    # Interactive mode
    if len(sys.argv) > 1:
        command = sys.argv[1]
        
        if command == "upload" and len(sys.argv) > 2:
            test_upload_file(sys.argv[2])
        elif command == "ingest_file" and len(sys.argv) > 2:
            test_ingest_from_file(sys.argv[2])
        elif command == "check_job" and len(sys.argv) > 2:
            test_check_job_status(sys.argv[2])
        elif command == "trigger" and len(sys.argv) > 3:
            job_type = sys.argv[2]
            job_config = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
            test_trigger_job(job_type, job_config)
        else:
            print(f"Unknown command: {command}")
            print("Usage:")
            print("  python client.py upload <file_path>")
            print("  python client.py ingest_file <file_id>")
            print("  python client.py check_job <job_id>")
            print("  python client.py trigger <job_type> <job_config_json>")


if __name__ == "__main__":
    main()

