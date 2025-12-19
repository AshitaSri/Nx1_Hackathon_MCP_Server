# MCP NexusOne MCP HTTP Streamable Server – Project Documentation

## 1. Project Overview

This project is an **MCP (Model Context Protocol) HTTP Streamable Server** that exposes a set of NexusOne data and job management capabilities as MCP tools over HTTP.

- Clients send **JSON-RPC 2.0** requests to `/mcp` (or `/mcp/stream` for streaming).
- The server routes each MCP **method** to a Python **tool function** in `app/tools/`.
- Each tool calls the **NexusOne REST API** using a shared HTTP client.
- Responses are wrapped back into **MCP-compliant JSON-RPC envelopes**.

High‑level responsibilities:

- **Flask app (`app/main.py`)**: HTTP endpoints, routing, tool registry.
- **MCP handler (`app/utils/mcp_handler.py`)**: JSON-RPC 2.0 parsing & envelope formatting, streaming.
- **Auth (`app/utils/auth.py`)**: Validates client API key (`MCP_SERVER_API_KEY`).
- **HTTP client (`app/utils/http_client.py`)**: Adds `Authorization-PSK` with `NX1_API_KEY` to all NexusOne calls.
- **Tools (`app/tools/*.py`)**: Implement the five MCP tools.
- **Client (`client/client.py`)**: Minimal Python client to call the MCP server.

### Streaming & Resiliency

The server is designed for production-ready reliability and real-time feedback:

- **Progressive Monitoring**: Tools like `ingest_from_file`, `ingest_from_database`, and `check_job_status` use polling loops (5-second intervals) to stream real-time status updates via NDJSON.
- **Transient Error Resiliency**: The polling logic is robust; if a status check request fails due to a network timeout or temporary API latency, the server notifies the client of the delay and keeps polling rather than giving up.
- **Dynamic Timeouts**: Timeouts are tailored per operation: 180s for ingestion submissions, 120s for uploads, and 60s for status monitoring.
- **Memory Protection**: A 16MB request size limit is enforced to prevent resource exhaustion.
- **Stream Cancellation**: If a client disconnects during a long-running streaming operation, the server detects the `GeneratorExit` and immediately terminates the polling loop to save resources.
- **Smart Defaults**: Automatically provides critical missing parameters (like `owner_id`) from `Config.DEFAULT_OWNER_ID` if not specified in the client request.
- **Enhanced Validation**: Provides detailed, human-readable error messages for missing or invalid parameters to help users debug ingestion requests quickly.

---

## 2. Project Structure

```text
MCP_Server/
├── run.py                         # Entry point to start Flask server
├── requirements.txt               # Python dependencies
├── env.example                    # Template for .env
├── README.md                      # High-level documentation & quick start
├── PROJECT_DOCUMENTATION.md       # This file - complete technical reference
├── ARCHITECTURE.md                # System architecture diagram (Mermaid)
├── TESTING_PAYLOAD_3.md          # Comprehensive 4-level testing guide
├── NX1_API_REF_FILE_INGEST.md    # File ingestion API reference
├── NX1_API_REF_DB_INGEST.md      # Database ingestion API reference
├── NX1_DB_INGEST_OVERVIEW.md     # Database ingestion overview
├── NX1_DB_INGEST_TASK.md         # Database ingestion task guide
├── interactive_test.py            # Interactive streaming test client
├── client/
│   └── client.py                  # Simple MCP client for local testing
└── app/
    ├── __init__.py                # Package marker
    ├── main.py                    # Flask app, endpoints, tool router
    ├── tools/
    │   ├── __init__.py            # Re-exports tool functions
    │   ├── upload_file.py         # upload_file tool implementation
    │   ├── ingest_from_file.py    # ingest_from_file tool (file-based ingest)
    │   ├── ingest_from_database.py# ingest_from_database tool (JDBC ingest)
    │   ├── check_job_status.py    # check_job_status tool
    │   └── trigger_job.py         # trigger_job tool
    └── utils/
        ├── __init__.py            # Utils package marker
        ├── config.py              # Config class, env loading, defaults
        ├── auth.py                # Client → MCP server authentication
        ├── http_client.py         # NexusOne HTTP client wrapper
        └── mcp_handler.py         # JSON-RPC & streaming helpers
```

---

## 3. Top-Level Entrypoint and Client

### 3.1 `run.py`

**Role:** Start the Flask MCP server.

- Imports `app` from `app.main` and `Config` from `app.utils.config`.
- Configures logging (`INFO` level).
- Logs:
  - Server name + version (`Config.MCP_SERVER_NAME`, `Config.MCP_SERVER_VERSION`)
  - Host + port (`Config.SERVER_HOST`, `Config.SERVER_PORT`)
  - NexusOne base URL (`Config.NX1_API_BASE_URL`)
- Calls:

```python
app.run(
    host=Config.SERVER_HOST,
    port=Config.SERVER_PORT,
    debug=Config.DEBUG
)
```

Run it with:

```bash
python run.py
```

### 3.2 `client/client.py`

**Role:** Simple MCP client for manual testing without an AI runtime.

Key elements:

- Config:
  - `MCP_SERVER_URL = "http://localhost:8765/mcp"`
  - `API_KEY = "your_mcp_server_key_here"` → must match `MCP_SERVER_API_KEY` in `.env`.

- `call_mcp_tool(method, params, request_id=1)`:
  - Builds JSON-RPC:
    ```json
    {
      "jsonrpc": "2.0",
      "method": "<method>",
      "params": { ... },
      "id": 1
    }
    ```
  - Sends POST to `MCP_SERVER_URL` with:
    - `Content-Type: application/json`
    - `Authorization-PSK: <API_KEY>`
  - Prints pretty JSON response.

- Helpers:
  - `test_upload_file(file_path)`
  - `test_ingest_from_file(file_id)` – this is a legacy helper; for the new ingestion API you’ll typically call `call_mcp_tool` directly with richer params.
  - `test_ingest_from_database(connection_string, query, database_type="postgresql")` – also legacy; see new JDBC params below.
  - `test_check_job_status(job_id)`
  - `test_trigger_job(job_type, job_config, job_id=None)`
  - `list_tools()` – calls `GET /mcp/tools`.

- `main()`:
  - Checks `/health`.
  - Prints list of tools.
  - Prints example usage and supports simple CLI commands:
    - `python client.py upload <file_path>`
    - `python client.py ingest_file <file_id>`
    - `python client.py check_job <job_id>`
    - `python client.py trigger <job_type> <job_config_json>`

---

## 4. Flask Application (`app/main.py`)

**Role:** HTTP server, MCP endpoints, tool routing.

Key features:

- Creates Flask app and enables CORS.
- Loads configuration from `Config`.
- **Request Size Limit**: Restricted to 16MB (`MAX_CONTENT_LENGTH`) for security.
- Imports and registers all tool functions into `TOOLS` dict:

```python
TOOLS = {
    "upload_file": upload_file_tool,
    "ingest_from_file": ingest_from_file_tool,
    "ingest_from_database": ingest_from_database_tool,
    "check_job_status": check_job_status_tool,
    "trigger_job": trigger_job_tool,
}
```

### Endpoints

- `GET /health`
  - Returns basic health info:
    ```json
    {
      "status": "healthy",
      "server": "<MCP_SERVER_NAME>",
      "version": "<MCP_SERVER_VERSION>"
    }
    ```

- `POST /mcp` (MCP HTTP endpoint, JSON-RPC 2.0)
  - Decorated with `@require_api_key` → requires valid `MCP_SERVER_API_KEY`.
  - Flow:
    1. `method, params, request_id = MCPHandler.parse_request()`.
    2. If method missing → `-32600 Invalid Request`.
    3. If unknown method → `-32601 Method not found`.
    4. Look up function in `TOOLS[method]`.
    5. Call tool: `result = tool_func(params or {}, request_id)`.
    6. Return `jsonify(result)` (already JSON-RPC 2.0 envelope).

- `POST /mcp/stream` (MCP HTTP Streamable endpoint)
  - Also protected by `@require_api_key`.
  - Same method + params parsing; returns NDJSON via `MCPHandler.handle_streaming_response`.
  - For now, it wraps the single tool result in a simple generator and streams it as one JSON line. The infrastructure supports more complex chunk streaming if tools are later adapted.

- `GET /mcp/tools`
  - Returns JSON-RPC-like object with:
    - `result.tools`: list of tool metadata (name, description, parameters).
    - `result.protocol_version`: `Config.MCP_PROTOCOL_VERSION`.
  - The parameter metadata for each tool is aligned with the current tool signatures (including the new `/api/dataingest/submit` ingestion API).

---

## 5. MCP Handler (`app/utils/mcp_handler.py`)

**Role:** Central place for MCP / JSON-RPC 2.0 envelope handling and streaming.

Main methods:

- `create_success_response(result, request_id=None)`:
  - Returns:
    ```json
    {
      "jsonrpc": "2.0",
      "result": <result>,
      "id": <request_id>
    }
    ```

- `create_error_response(error_code, error_message, error_data=None, request_id=None)`:
  - Returns:
    ```json
    {
      "jsonrpc": "2.0",
      "error": {
        "code": error_code,
        "message": error_message,
        "data": <error_data?>
      },
      "id": <request_id>
    }
    ```

- `parse_request() -> (method, params, request_id)`:
  - Reads JSON body from `flask.request`.
  - Safe parsing with error logging.
  - Returns `(None, None, None)` on failure.

- `handle_streaming_response(result_generator)`:
  - Accepts a generator that yields **dicts**.
  - Serializes each chunk as JSON with trailing `\n` and streams it.
  - On streaming error, emits a JSON-RPC `-32603` error chunk.
  - Response mimetype: `application/x-ndjson`.

---

## 6. Configuration (`app/utils/config.py`)

**Role:** Central configuration with environment-variable backing.

Uses `python-dotenv` to load `.env`.

`Config` fields:

- **NexusOne API**
  - `NX1_API_KEY` – used by `http_client.py` to talk to NexusOne.
  - `NX1_API_BASE_URL` – default `https://aiapi.rapid.nx1cloud.com`.

- **MCP Server Authentication**
  - `MCP_SERVER_API_KEY` – key that clients must send to call `/mcp` and `/mcp/stream`.

- **Server**
  - `SERVER_HOST` – default `0.0.0.0`.
  - `SERVER_PORT` – default `8765`.
  - `DEBUG` – boolean from `DEBUG` env var.

- **MCP Metadata**
  - `MCP_PROTOCOL_VERSION`, `MCP_SERVER_NAME`, `MCP_SERVER_VERSION`.
  
- **Default Parameters**
  - `DEFAULT_OWNER_ID`: Default user email for ingestion jobs (prevents 404 errors).

---

## 7. Authentication (`app/utils/auth.py`)

**Role:** Validate **client → MCP server** API keys.

### `get_api_key_from_request()`

Checks multiple header formats, in order:

1. `Authorization-PSK: <key>` (primary)
2. `Authorization: Bearer <key>`
3. `X-API-Key: <key>`
4. `API-Key: <key>`

Returns the first non-empty key or `None`.

### `require_api_key(f)` decorator

Used on `/mcp` and `/mcp/stream`.

- Gets `api_key` from request headers.
- Compares against `Config.MCP_SERVER_API_KEY`.
- Rejects with JSON-RPC error `-32001` if:
  - Key is missing, or
  - Key != `MCP_SERVER_API_KEY`, or
  - `MCP_SERVER_API_KEY` is still placeholder.
- Otherwise, logs debug and calls the wrapped endpoint.

This ensures only clients with the correct **MCP server key** can call tools.

---

## 8. HTTP Client (`app/utils/http_client.py`)

**Role:** Wraps `requests` for all **MCP server → NexusOne API** calls.

### `NexusOneHTTPClient.__init__`

- Reads:
  - `self.base_url = Config.NX1_API_BASE_URL`
  - `self.api_key = Config.NX1_API_KEY`
- Validates `NX1_API_KEY` is set and not a placeholder; otherwise raises `ValueError` so the server **fails fast** if misconfigured.

### `_get_headers(additional_headers=None)`

- Re-validates `self.api_key`.
- Returns:

```python
{
  "Authorization-PSK": self.api_key,
  "Content-Type": "application/json",
  **(additional_headers or {})
}
```

### `post(endpoint, data=None, files=None, additional_headers=None)`

- Builds URL: `self.base_url + endpoint`.
- Uses `_get_headers`.
- If `files` given, removes `Content-Type` (let `requests` handle multipart).
- Logs request and calls `requests.post`.
- `json=data` when no files, or `data=data` when files present.
- Raises on HTTP error and returns `response.json()` on success.

### `get(endpoint, params=None, additional_headers=None, timeout=None)`

- Similar logic for GET requests with query params.
- **Default timeout:** 60 seconds (increased from 30s for better streaming stability).
- Handles non-JSON responses gracefully.

### Global instance

`http_client = NexusOneHTTPClient()`  
→ Reused across all tools (`upload_file`, `ingest_from_file`, etc.).

---

## 9. Tools (`app/tools/*.py`)

Each tool is an **MCP method implementation** that:

1. Validates `params`.
2. Calls NexusOne API via `http_client`.
3. Wraps output in MCP success or error envelopes using `MCPHandler`.

### 9.1 `upload_file.py` – `upload_file`

**Purpose:** Upload a file to NexusOne. Supports two methods:
1. **Local file upload**: Upload a file from the server's filesystem
2. **URL-based upload**: Upload a file from a public URL

- **Resilience Fix**: If the NexusOne API returns a `null` or missing `s3_url`, the MCP server automatically constructs it using the `bucket_name` and file `id` (e.g., `s3://{bucket}/{id}`). This ensures the path is always available for the next ingestion step.

- **NexusOne endpoints:**
  - `POST /api/files/file` (for local files)
  - `POST /api/files/url` (for URL-based uploads)
- **Expected params:**
  - `file_path` (str, required)
  - `file_name` (str, optional)
  - `metadata` (dict, optional)

**Flow:**

- Checks `file_path` is present and file exists.
- Opens file in binary mode; builds multipart `files` payload.
- Optionally includes `metadata` in `data`.
- Calls:

```python
response = http_client.post(
    endpoint="/api/files/file",
    data=data,
    files=files
)
```

- Returns MCP success with:
  - `file_id` (from NexusOne),
  - `file_path` (S3 URL, automatically constructed if null),
  - `file_name`,
  - `status: "uploaded"`,
  - `details` (raw NexusOne response).

---

### 9.2 `ingest_from_file.py` – `ingest_from_file`

**Purpose:** Create a file-based ingestion job via **NexusOne `/api/dataingest/submit`**.

- **NexusOne endpoint:** `POST /api/dataingest/submit`
- **Ingestion type:** `"ingesttype": "file"`
- **Streaming Support:** ✅ Yes (`ingest_from_file_tool_streaming`)

**Params:**

- **Required:**
  - `name`: Ingestion job name.
  - `file_path` OR `file_id`: S3 URL (preferred) or UUID of uploaded file.
  - `schema_name`: Target schema.
  - `table`: Target table.
  - `mode`: One of `"append"`, `"overwrite"`, `"merge"`.

- **Optional:**
  - `file_format`: `csv` (default), `orc`, `xml`, `parquet`, `xls`.
  - `file_read_options`: object with read options (default: `{}`).
  - `schedule`: cron expression.
  - `merge`: columns for matching when `mode="merge"`.
  - `domain`: DataHub domain (default: `""`).
  - `tags`: array of strings.
  - `owner_id`: User email (auto-filled from `Config.DEFAULT_OWNER_ID` if missing).

**Flow:**

- **Enhanced Validation:** Provides human-readable error messages for missing fields.
- Validates required fields; returns `-32602` with descriptive messages.
- Validates `mode` is in `["append", "overwrite", "merge"]`.
- **Smart Defaults:** Auto-fills `owner_id` if not provided (prevents 404 "DAG not ready" errors).
- Builds `data` per the NexusOne spec and calls:

```python
response = http_client.post(
    endpoint="/api/dataingest/submit",
    data=data
)
```

- Returns:
  - `job_id`
  - `flow_url`
  - `file_path`, `file_id`, `schema_name`, `table`
  - `error` (if any from NexusOne)
  - `details` (full NexusOne response).

**Streaming Version (`ingest_from_file_tool_streaming`):**
- Submits ingestion job
- Polls job status every 5 seconds
- Yields progress updates until completion or timeout (60 polls max)
- Handles transient errors gracefully

---

### 9.3 `ingest_from_database.py` – `ingest_from_database`

**Purpose:** Create a JDBC-based ingestion job via **`/api/dataingest/submit`**.

- **NexusOne endpoint:** `POST /api/dataingest/submit`
- **Ingestion type:** `"ingesttype": "jdbc"`
- **Streaming Support:** ✅ Yes (`ingest_from_database_tool_streaming`)

**Required params:**

- `name`: Job name.
- `jdbc_url`: JDBC connection URL (e.g., `jdbc:postgresql://host:5432/db`).
- `jdbc_username`: Database username.
- `jdbc_password`: Database password.
- `jdbc_type`: **Strategy** - must be `"query"` or `"table"` (NOT database engine type).
- `schema_name`: Target schema.
- `table`: Target table.
- `mode`: `"append" | "overwrite" | "merge"`.

**Conditional params (based on `jdbc_type`):**

- If `jdbc_type` is `"query"`:
  - `jdbc_query` (required): SQL query statement.
  - `jdbc_schema` and `jdbc_table` are NOT included in payload.
- If `jdbc_type` is `"table"`:
  - `jdbc_schema` (required): Source database schema.
  - `jdbc_table` (required): Source table name.
  - `jdbc_query` is NOT included in payload.

**Optional params:**

- `owner_id`: User email (auto-filled from `Config.DEFAULT_OWNER_ID` if missing).
- `schedule`: Cron expression.
- `merge`: Columns for matching when `mode="merge"`.
- `domain`: DataHub domain.
- `tags`: Array of strings.

**Flow:**

- **Enhanced Validation:** Provides human-readable error messages for missing/incorrect fields.
- Validates all required fields with descriptive error messages.
- Validates `jdbc_type` is `"query"` or `"table"`.
- Validates conditional requirements based on strategy.
- **Smart Defaults:** Auto-fills `owner_id` if not provided.
- Builds `data` for NexusOne (excludes irrelevant fields based on strategy):

```python
data = {
    "name": name,
    "ingesttype": "jdbc",
    "schema_name": schema_name,
    "table": table,
    "mode": mode,
    "jdbc_url": jdbc_url,
    "jdbc_username": jdbc_username,
    "jdbc_password": jdbc_password,
    "jdbc_type": jdbc_type_lower,  # "query" or "table"
    "owner_id": owner_id,  # Auto-filled if missing
    # Strategy-specific fields added conditionally
}
```

- Calls `/api/dataingest/submit` and returns MCP success with:
  - `job_id`, `flow_url`, `jdbc_type`, `schema_name`, `table`, `error`, `details`.

**Streaming Version (`ingest_from_database_tool_streaming`):**
- Submits ingestion job
- Polls job status every 5 seconds
- Yields progress updates until completion or timeout (120 polls max for DB ingests)
- Handles transient errors gracefully

**Key Implementation Details:**
- Does NOT include `jdbc_schema`/`jdbc_table` when using `"query"` strategy (NexusOne API requirement).
- Does NOT include `jdbc_query` when using `"table"` strategy.

---

### 9.4 `check_job_status.py` – `check_job_status`

**Purpose:** Query the status of an ingestion/processing job.

- **NexusOne endpoint:** `GET /api/jobs/{job_id}` (confirmed)
- **Streaming Support:** ✅ Yes (`check_job_status_tool_streaming`)

**Params:**

- `job_id` (string, required): Job UUID.

**Flow:**

- Validates `job_id`.
- Calls:

```python
response = http_client.get(
    endpoint=f"/api/jobs/{job_id}"
)
```

- Returns complete JobModel fields:
  - `job_id`, `owner_id`, `job_type`, `job_name`
  - `source`, `destination`, `schedule`
  - `status`, `status_message`
  - `created_at`, `last_started_at`, `last_completed_at`, `last_failed_at`
  - `is_deleted`, `deleted_at`
  - `details` (full NexusOne response)

**Streaming Version (`check_job_status_tool_streaming`):**
- Fetches initial status
- If status is `new`, `running`, or `pending`, starts polling loop:
  - Polls every 5 seconds
  - Yields progress updates with current status
  - Continues until status changes or max polls (60) reached
  - Handles transient errors (timeouts) gracefully
- Yields final status when complete

---

### 9.5 `trigger_job.py` – `trigger_job`

**Purpose:** Trigger or re-trigger a NexusOne job.

- **NexusOne endpoint:** `POST /api/jobs/{job_id}/trigger` (confirmed)
- **Note:** No request body required, only `job_id` in path

**Params:**

- `job_id` (string, required): Job UUID to trigger.

**Flow:**

- Validates `job_id`.
- Calls:

```python
response = http_client.post(
    endpoint=f"/api/jobs/{job_id}/trigger"
    # No data parameter - empty body
)
```

- Handles both string and JSON responses from NexusOne API.
- Returns:
  - `job_id`
  - `status`: `"triggered"`
  - `message`: Success message from API
  - `details`: Full response

---

## 10. Authentication & Keys Summary

Two keys, two directions:

1. **`MCP_SERVER_API_KEY`** – client → MCP server
   - Stored in `.env`.
   - Used by `auth.py` to validate incoming requests (`Authorization-PSK`).
2. **`NX1_API_KEY`** – MCP server → NexusOne
   - Stored in `.env`.
   - Used by `http_client.py` to set `Authorization-PSK` when calling NexusOne.

Both are required and validated; details are in `AUTHENTICATION.md` and `KEY_EXPLANATION.md`.

---

## 11. How to Run and Test

### Run Server

```bash
pip install -r requirements.txt
cp env.example .env
# Edit .env and set NX1_API_KEY and MCP_SERVER_API_KEY
python run.py
```

### Basic Checks

```bash
curl http://localhost:8765/health
curl http://localhost:8765/mcp/tools
```

### Example MCP Call (upload_file)

```bash
curl -X POST http://localhost:8765/mcp \
  -H "Authorization-PSK: <MCP_SERVER_API_KEY>" \
  -H "Content-Type: application/json" \
  -d '{
    "jsonrpc": "2.0",
    "method": "upload_file",
    "params": { "file_path": "test.txt" },
    "id": 1
  }'
```

## 12. Key Challenges & Solutions

### Challenge 1: Database Ingestion Documentation Gap

**Problem:** No clear documentation on required parameters for JDBC ingestion, leading to trial-and-error testing.

**Solution:**
- Systematic testing to identify mandatory vs optional fields
- Created comprehensive API reference documentation (`NX1_API_REF_DB_INGEST.md`)
- Implemented enhanced validation with human-readable error messages
- Discovered `jdbc_type` refers to strategy (`"query"` or `"table"`), not database engine

**Outcome:** Complete documentation set that helps developers avoid common pitfalls.

### Challenge 2: Airflow Version Mismatch

**Problem:** NexusOne backend calling deprecated Airflow v1/v2 endpoints after upgrade to v3, causing 409/405 errors.

**Solution:**
- Identified as external infrastructure issue (not MCP server code)
- Enhanced error messages to explain the problem clearly
- Documented workaround for users

**Outcome:** Users understand the issue is on NexusOne's side, not their requests.

### Challenge 3: Streaming Resiliency

**Problem:** Network timeouts causing streaming to fail prematurely with `unknown` status.

**Solution:**
- Increased GET request timeout from 30s to 60s
- Implemented transient error handling in polling loops
- Server continues polling after temporary failures
- Clear status updates during retry attempts

**Outcome:** Robust streaming that handles real-world network conditions.

---

## 13. Additional Documentation Files

- **`ARCHITECTURE.md`**: Mermaid diagram of system architecture
- **`TESTING_PAYLOAD_3.md`**: 4-level comprehensive testing guide
- **`NX1_API_REF_FILE_INGEST.md`**: File ingestion API reference
- **`NX1_API_REF_DB_INGEST.md`**: Database ingestion API reference
- **`NX1_DB_INGEST_OVERVIEW.md`**: Database ingestion overview (user guide)
- **`NX1_DB_INGEST_TASK.md`**: Database ingestion task guide (user guide)

---

This file (`PROJECT_DOCUMENTATION.md`) is intended as your one‑stop **technical reference**: it ties the file structure to the behavior of each module and tool, so you can quickly reason about, modify, or present the MCP NexusOne server. 


