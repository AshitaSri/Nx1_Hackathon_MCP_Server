# 🚀 NexusOne MCP HTTP Streamable Server

A production-ready **Model Context Protocol (MCP) HTTP Streamable Server** that seamlessly integrates NexusOne's data platform with AI clients like Cursor, Claude Desktop, and ChatGPT. Built for the **NexusOne Hackathon 2024**.

[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![Flask](https://img.shields.io/badge/flask-2.3+-green.svg)](https://flask.palletsprojects.com/)
[![MCP Protocol](https://img.shields.io/badge/MCP-HTTP%20Streamable-orange.svg)](https://modelcontextprotocol.io)


## ✨ Key Features


https://github.com/user-attachments/assets/cd94ab5a-cc64-401e-b242-939a5e871854


| Feature | Benefit |
|---------|---------|
| **HTTP Streamable Protocol** | Real-time progress updates via NDJSON streaming |
| **Progressive Monitoring** | Automatic polling for long-running jobs (5s intervals) |
| **Smart Defaults** | Auto-fills critical parameters like `owner_id` |
| **Enhanced Validation** | Human-readable error messages with field guidance |
| **Transient Error Resiliency** | Continues polling after network timeouts |
| **Stream Cancellation** | Detects client disconnects and stops server-side polling |
| **Comprehensive Documentation** | API references, user guides, and testing suites |

## 🛠️ Quick Start

### Prerequisites
- Python 3.9+
- NexusOne API Key
- pip

### Installation

```bash
# Clone the repository
git clone <your-repo-url>
cd MCP_Server

# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp env.example .env
# Edit .env and add your keys:
# NX1_API_KEY=your_nexusone_key
# MCP_SERVER_API_KEY=your_mcp_server_key
```

### Run Server

```bash
python run.py
```

Server starts on `http://localhost:8765`

### Verify Installation

```bash
curl http://localhost:8765/health
```

Expected response:
```json
{
  "status": "healthy",
  "server": "nexusone-mcp-server",
  "version": "1.0.0"
}
```

## 📡 Available Tools

### 1. `upload_file`
Upload files to NexusOne (local path or public URL)

**Parameters:**
- `file_path` (string): Local file path OR
- `source_url` (string): Public URL to file
- `name` (string, required for URL uploads): File name
- `file_name` (string, optional): Custom filename for local uploads
- `metadata` (object, optional): Additional metadata

**Features:**
- Automatically constructs S3 URL if API returns null
- Supports both local and remote file uploads

### 2. `ingest_from_file` ⚡ Streaming
Ingest data from uploaded files with real-time streaming

**Required Parameters:**
- `name`: Job name
- `file_path` or `file_id`: Source file (S3 URL or UUID)
- `schema_name`: Target schema
- `table`: Target table
- `mode`: `append`, `overwrite`, or `merge`

**Optional Parameters:**
- `file_format`: `csv`, `parquet`, `orc`, `xml`, `xls` (default: `csv`)
- `file_read_options`: Reading options object
- `owner_id`: User email (auto-filled if missing)
- `schedule`: Cron expression
- `domain`: DataHub domain
- `tags`: Array of tags

### 3. `ingest_from_database` ⚡ Streaming
JDBC-based database ingestion with query/table strategies

**Required Parameters:**
- `name`: Job name
- `jdbc_url`: JDBC connection string
- `jdbc_username`: Database username
- `jdbc_password`: Database password
- `jdbc_type`: `"query"` or `"table"` (strategy, not database type)
- `schema_name`: Target schema
- `table`: Target table
- `mode`: `append`, `overwrite`, or `merge`

**Conditional Parameters:**
- If `jdbc_type` is `"query"`: `jdbc_query` (SQL statement)
- If `jdbc_type` is `"table"`: `jdbc_schema` + `jdbc_table`

**Optional Parameters:**
- `owner_id`: User email (auto-filled if missing)
- `schedule`: Cron expression
- `merge`: Merge columns (for merge mode)
- `domain`: DataHub domain
- `tags`: Array of tags

### 4. `check_job_status` ⚡ Streaming
Monitor job progress with streaming updates

**Parameters:**
- `job_id` (string, required): Job UUID

**Returns:** Complete job details including status, timestamps, and metadata

### 5. `trigger_job`
Manually trigger jobs to run immediately

**Parameters:**
- `job_id` (string, required): Job UUID

**Returns:** Trigger confirmation message

⚡ = Supports streaming via `/mcp/stream` endpoint

## 🧪 Testing

### Interactive Testing
```bash
python3 interactive_test.py
```

### Direct API Testing
See **[TESTING_PAYLOAD_3.md](TESTING_PAYLOAD_3.md)** for comprehensive 4-level testing guide:
- Level 1: Direct NexusOne API (Postman)
- Level 2: MCP Server Standard (Postman)
- Level 3: MCP Server Streaming (Interactive script)
- Level 4: Cursor Agent Testing (AI prompts)

### Quick Test Example

```bash
# Upload file
curl -X POST http://localhost:8765/mcp \
  -H "Content-Type: application/json" \
  -H "Authorization-PSK: YOUR_MCP_SERVER_KEY" \
  -d '{
    "jsonrpc": "2.0",
    "method": "upload_file",
    "params": {"file_path": "/path/to/file.csv"},
    "id": 1
  }'
```

## 📚 Documentation

- **[PROJECT_DOCUMENTATION.md](PROJECT_DOCUMENTATION.md)** - Complete technical reference
- **[NX1_API_REF_FILE_INGEST.md](NX1_API_REF_FILE_INGEST.md)** - File ingestion API reference
- **[NX1_API_REF_DB_INGEST.md](NX1_API_REF_DB_INGEST.md)** - Database ingestion API reference
- **[NX1_DB_INGEST_OVERVIEW.md](NX1_DB_INGEST_OVERVIEW.md)** - Database ingestion overview
- **[NX1_DB_INGEST_TASK.md](NX1_DB_INGEST_TASK.md)** - Database ingestion task guide
- **[TESTING_PAYLOAD_3.md](TESTING_PAYLOAD_3.md)** - Complete testing guide
- **[ARCHITECTURE.md](ARCHITECTURE.md)** - System architecture diagram (Mermaid)

## 🏗️ Architecture

```
AI Client (Cursor/Claude) 
    ↓ JSON-RPC 2.0
MCP HTTP Streamable Server
    ↓ REST API (Authorization-PSK)
NexusOne Platform
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for detailed Mermaid diagram.

## 🎯 Key Challenges Solved

### Challenge 1: Database Ingestion Documentation Gap
**Problem**: No clear documentation on required parameters for JDBC ingestion  
**Solution**: Systematic testing + comprehensive API reference documentation

### Challenge 2: Airflow Version Mismatch
**Problem**: NexusOne backend calling deprecated Airflow v1/v2 endpoints  
**Solution**: Enhanced error messages to explain external infrastructure issues

### Challenge 3: Streaming Resiliency
**Problem**: Network timeouts causing streaming to fail  
**Solution**: Transient error handling with automatic retry logic

## 🔒 Security

- **Dual Authentication**: Separate keys for client→server and server→NexusOne
- **Request Size Limits**: 16MB maximum payload
- **Environment-based Configuration**: Never commit secrets
- **API Key Validation**: Strict validation on both authentication layers

## 🚀 Production Features

- **Dynamic Timeouts**: 180s (ingestion), 120s (uploads), 60s (status)
- **Memory Protection**: 16MB request size limit
- **Stream Cancellation**: Immediate cleanup on client disconnect
- **Smart Defaults**: Auto-fill critical missing parameters
- **Enhanced Error Messages**: Human-readable validation errors

## 🐛 Troubleshooting

### Server won't start
- Check port 8765: `lsof -i :8765`
- Verify Python 3.9+: `python3 --version`
- Check dependencies: `pip list`

### Authentication errors
- Verify `.env` file exists with both keys
- Check `Authorization-PSK` header format
- Ensure keys are not placeholders

### Job creation fails
- Ensure `owner_id` is provided (or default is set)
- Check NexusOne API status
- Review server logs for detailed errors

## 📊 Project Structure

```
MCP_Server/
├── app/
│   ├── main.py                 # Flask application & routing
│   ├── tools/                   # MCP tool implementations
│   │   ├── upload_file.py
│   │   ├── ingest_from_file.py
│   │   ├── ingest_from_database.py
│   │   ├── check_job_status.py
│   │   └── trigger_job.py
│   └── utils/                   # Utility modules
│       ├── config.py            # Configuration management
│       ├── auth.py              # Authentication
│       ├── http_client.py       # NexusOne API client
│       └── mcp_handler.py       # MCP protocol handler
├── client/
│   └── client.py               # Simple test client
├── interactive_test.py         # Interactive streaming tester
├── requirements.txt            # Python dependencies
├── env.example                 # Environment template
└── Documentation files...
```

## 📝 Example: Complete Workflow

### 1. Upload File
```json
{
  "jsonrpc": "2.0",
  "method": "upload_file",
  "params": {
    "file_path": "/Users/data/sales.csv"
  },
  "id": 1
}
```

### 2. Ingest from File (Streaming)
```json
{
  "jsonrpc": "2.0",
  "method": "ingest_from_file",
  "params": {
    "name": "sales_ingest",
    "file_path": "s3://bucket/file-id",
    "schema_name": "demo_schema",
    "table": "sales_data",
    "mode": "append",
    "file_format": "csv"
  },
  "id": 2
}
```
**Use `/mcp/stream` endpoint for real-time progress updates**

### 3. Check Status (Streaming)
```json
{
  "jsonrpc": "2.0",
  "method": "check_job_status",
  "params": {
    "job_id": "job-uuid-here"
  },
  "id": 3
}
```

## 🔗 Links

- [MCP Specification](https://modelcontextprotocol.io)
- [NexusOne API Docs](https://aiapi.rapid.nx1cloud.com/docs)
- [JSON-RPC 2.0 Spec](https://www.jsonrpc.org/specification)
- [Flask Documentation](https://flask.palletsprojects.com/)

## 📄 License

Created for NexusOne Hackathon 2024

## 👥 Contributors

Built for NexusOne Hackathon 2024

---

**Ready to get started?** Check out [TESTING_PAYLOAD_3.md](TESTING_PAYLOAD_3.md) for complete examples!
