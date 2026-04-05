# Connection Guide

This document explains how to start the service, connect to it, and use it from other programs.

## 1. Prerequisites

- Python 3.12+
- Project dependencies installed in `.venv`
- A declared SEC user agent

Set the required user agent before starting the service:

```bash
export EDGAR_USER_AGENT="Example Company admin@example.com"
```

Optional settings:

```bash
export EDGAR_TIMEOUT_SECONDS=30
export EDGAR_RATE_LIMIT_PER_SECOND=8
export EDGAR_MAX_RETRIES=3
export EDGAR_SERVICE_HOST=127.0.0.1
export EDGAR_SERVICE_PORT=8000
```

## 2. Start the service

```bash
.venv/bin/python -m edgar_client serve --host 127.0.0.1 --port 8000
```

You can verify that it started successfully:

```bash
curl http://127.0.0.1:8000/healthz
```

Expected response:

```json
{"status":"ok"}
```

## 3. Connect over REST

Base URL:

```text
http://127.0.0.1:8000
```

Interactive API docs:

- `GET /docs`
- `GET /openapi.json`

### Available REST endpoints

- `GET /`
- `GET /healthz`
- `GET /api/submissions/{cik}`
- `GET /api/filings/{cik}`
- `GET /api/company-facts/{cik}`
- `GET /api/company-concept/{cik}/{taxonomy}/{concept}`
- `GET /api/frame/{taxonomy}/{concept}/{unit}/{frame}`
- `GET /api/filing-url/{cik}/{accession_number}`

### Example REST calls

Get company submissions:

```bash
curl http://127.0.0.1:8000/api/submissions/320193
```

List recent and historical 10-K filings:

```bash
curl "http://127.0.0.1:8000/api/filings/320193?limit=10&include_history=true&form=10-K"
```

Get company facts:

```bash
curl http://127.0.0.1:8000/api/company-facts/320193
```

Get a specific XBRL concept:

```bash
curl http://127.0.0.1:8000/api/company-concept/320193/us-gaap/Assets
```

Get an XBRL frame:

```bash
curl http://127.0.0.1:8000/api/frame/us-gaap/Assets/USD/CY2024Q4I
```

Build archive URLs for a filing:

```bash
curl "http://127.0.0.1:8000/api/filing-url/320193/0000320193-25-000079?primary_document=a10-k20259272025.htm"
```

### Example Python REST client

```python
import requests

base_url = "http://127.0.0.1:8000"

response = requests.get(f"{base_url}/api/submissions/320193", timeout=30)
response.raise_for_status()

payload = response.json()
print(payload["name"], payload["tickers"])
```

## 4. Connect over MCP

This service supports two MCP transports:

- Streamable HTTP: `/mcp`
- SSE: `/sse`

If your MCP client supports streamable HTTP, use that first. It is the simpler integration path.

### MCP streamable HTTP

Endpoint:

```text
http://127.0.0.1:8000/mcp
```

The tool names exposed by the server are:

- `get_submissions`
- `list_filings`
- `get_company_facts`
- `get_company_concept`
- `get_frame`
- `get_filing_urls`

Example MCP client configuration values:

```text
transport: streamable_http
url: http://127.0.0.1:8000/mcp
```

### MCP SSE

Endpoints:

```text
GET  http://127.0.0.1:8000/sse
POST http://127.0.0.1:8000/sse/messages/?session_id=...
```

Example MCP client configuration values:

```text
transport: sse
url: http://127.0.0.1:8000/sse
```

### MCP tool arguments

`get_submissions`

```json
{"cik":"320193"}
```

`list_filings`

```json
{"cik":"320193","limit":5,"include_history":true,"form":["10-K"]}
```

`get_company_facts`

```json
{"cik":"320193"}
```

`get_company_concept`

```json
{"cik":"320193","taxonomy":"us-gaap","concept":"Assets"}
```

`get_frame`

```json
{"taxonomy":"us-gaap","concept":"Assets","unit":"USD","frame":"CY2024Q4I"}
```

`get_filing_urls`

```json
{
  "cik":"320193",
  "accession_number":"0000320193-25-000079",
  "primary_document":"a10-k20259272025.htm"
}
```

## 5. Operational notes

- The service does not require inbound authentication by default.
- The service does require `EDGAR_USER_AGENT` for outbound SEC requests.
- The service enforces one shared outbound SEC rate limit across all requests handled by the process.
- The FastAPI docs are useful for REST consumers, while MCP clients should discover tools from the MCP endpoint directly.
- The service is intended for server-side use, not direct browser calls to SEC.

## 6. Troubleshooting

Missing user agent:

```text
error: SEC programmatic access requires a declared User-Agent.
```

Fix:

```bash
export EDGAR_USER_AGENT="Example Company admin@example.com"
```

Service not reachable:

- Confirm the process is running
- Confirm the correct host and port
- Check `curl http://127.0.0.1:8000/healthz`

SEC 403 responses:

- Confirm the user agent is declared and meaningful
- Lower request volume
- Avoid running multiple processes from the same IP at a combined rate above the SEC ceiling
