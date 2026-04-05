# edgar-client

`edgar-client` is a Python client and service wrapper for the SEC EDGAR APIs. It provides:

- A typed Python library for EDGAR submissions and XBRL endpoints
- A CLI for local use
- A FastAPI service for other programs
- MCP transports over HTTP and SSE so MCP-capable tools can call EDGAR through one shared service

## What it covers

- `data.sec.gov/submissions/CIK##########.json`
- `data.sec.gov/api/xbrl/companyfacts/CIK##########.json`
- `data.sec.gov/api/xbrl/companyconcept/CIK##########/{taxonomy}/{concept}.json`
- `data.sec.gov/api/xbrl/frames/{taxonomy}/{concept}/{unit}/{frame}.json`
- Official bulk ZIP downloads for `submissions.zip` and `companyfacts.zip`

## SEC limitations this tool enforces

- A declared `User-Agent` is required for all outbound SEC requests
- The default client-side rate limit is `8` requests per second
- Configuration above the SEC's published `10` requests per second ceiling is rejected
- The EDGAR APIs do not support browser CORS, so this project is intended for local or server-side use
- Large dataset pulls should use the bulk ZIP endpoints instead of repeated live API calls

Official SEC references:

- https://www.sec.gov/search-filings/edgar-application-programming-interfaces
- https://www.sec.gov/about/webmaster-frequently-asked-questions

## Quick start

Create a declared SEC user agent:

```bash
export EDGAR_USER_AGENT="Example Company admin@example.com"
```

Use the CLI:

```bash
.venv/bin/python -m edgar_client submissions 320193
.venv/bin/python -m edgar_client company-facts 320193
.venv/bin/python -m edgar_client company-concept 320193 us-gaap Assets
.venv/bin/python -m edgar_client frame us-gaap Assets USD CY2024Q4I
.venv/bin/python -m edgar_client filings 320193 --limit 5
.venv/bin/python -m edgar_client bulk-download submissions /tmp/submissions.zip
```

Use the library:

```python
from edgar_client import EdgarClient

client = EdgarClient.from_env()

submissions = client.get_submissions("320193")
facts = client.get_company_facts("320193")
assets = client.get_company_concept("320193", "us-gaap", "Assets")

for filing in client.iter_all_filings("320193"):
    print(filing.form, filing.filingDate, filing.accessionNumber)
    break
```

## Run the service

Start the FastAPI + MCP service:

```bash
export EDGAR_USER_AGENT="Example Company admin@example.com"
.venv/bin/python -m edgar_client serve --host 127.0.0.1 --port 8000
```

Once running:

- REST base URL: `http://127.0.0.1:8000`
- OpenAPI schema: `http://127.0.0.1:8000/openapi.json`
- Swagger UI: `http://127.0.0.1:8000/docs`
- MCP streamable HTTP endpoint: `http://127.0.0.1:8000/mcp`
- MCP SSE endpoint: `http://127.0.0.1:8000/sse`

## REST endpoints

- `GET /`
- `GET /healthz`
- `GET /api/submissions/{cik}`
- `GET /api/filings/{cik}?limit=100&include_history=true&form=10-K`
- `GET /api/company-facts/{cik}`
- `GET /api/company-concept/{cik}/{taxonomy}/{concept}`
- `GET /api/frame/{taxonomy}/{concept}/{unit}/{frame}`
- `GET /api/filing-url/{cik}/{accession_number}?primary_document=...`

Example:

```bash
curl http://127.0.0.1:8000/api/submissions/320193
curl "http://127.0.0.1:8000/api/filings/320193?limit=5&form=10-K"
curl http://127.0.0.1:8000/api/company-facts/320193
```

## MCP tools

The MCP server exposes the EDGAR operations under these tool names:

- `get_submissions`
- `list_filings`
- `get_company_facts`
- `get_company_concept`
- `get_frame`
- `get_filing_urls`

The metadata endpoints `/` and `/healthz` are available over REST but are not exposed as MCP tools.

## More documentation

- [Connection Guide](/home/aaron/Source/edgar-client/docs/CONNECTING.md)

## Environment variables

- `EDGAR_USER_AGENT`
- `EDGAR_TIMEOUT_SECONDS`
- `EDGAR_RATE_LIMIT_PER_SECOND`
- `EDGAR_MAX_RETRIES`
- `EDGAR_SERVICE_HOST`
- `EDGAR_SERVICE_PORT`

## Notes

The service uses one shared EDGAR client instance, so SEC request headers and rate limiting are applied consistently across all incoming REST and MCP requests.
