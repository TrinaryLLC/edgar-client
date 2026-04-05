from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi_mcp import FastApiMCP
from pydantic import BaseModel, ConfigDict

from .client import (
    EdgarClient,
    EdgarClientConfig,
    filing_directory_url,
    filing_document_url,
)
from .models import (
    CompanyConceptResponse,
    CompanyFactsResponse,
    RecentFiling,
    SubmissionResponse,
    FrameResponse,
)

SERVICE_TITLE = "EDGAR Client Service"
SERVICE_DESCRIPTION = (
    "REST and MCP service over the SEC EDGAR APIs. "
    "A declared EDGAR_USER_AGENT is required for all outbound SEC requests."
)
MCP_HTTP_PATH = "/mcp"
MCP_SSE_PATH = "/sse"


class ServiceInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    service: str
    mcp_http_path: str
    mcp_sse_path: str
    user_agent_configured: bool
    rate_limit_per_second: float


class FilingUrlResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    directory_url: str
    document_url: str | None = None


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.edgar_client = EdgarClient(EdgarClientConfig.from_env())
        yield

    app = FastAPI(
        title=SERVICE_TITLE,
        version="0.1.0",
        description=SERVICE_DESCRIPTION,
        lifespan=lifespan,
    )

    @app.get("/", response_model=ServiceInfo, tags=["meta"], operation_id="service_info")
    async def service_info(request: Request) -> ServiceInfo:
        client = _get_client(request)
        return ServiceInfo(
            service=SERVICE_TITLE,
            mcp_http_path=MCP_HTTP_PATH,
            mcp_sse_path=MCP_SSE_PATH,
            user_agent_configured=bool(client.config.user_agent),
            rate_limit_per_second=client.config.rate_limit_per_second,
        )

    @app.get("/healthz", tags=["meta"], operation_id="service_healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get(
        "/api/submissions/{cik}",
        response_model=SubmissionResponse,
        tags=["edgar"],
        operation_id="get_submissions",
        summary="Get EDGAR submissions by CIK",
    )
    async def get_submissions(cik: str, request: Request) -> SubmissionResponse:
        client = _get_client(request)
        return await run_in_threadpool(client.get_submissions, cik)

    @app.get(
        "/api/filings/{cik}",
        response_model=list[RecentFiling],
        tags=["edgar"],
        operation_id="list_filings",
        summary="List filing records for a company",
    )
    async def list_filings(
        cik: str,
        request: Request,
        limit: int = Query(100, ge=1, le=1000),
        include_history: bool = Query(
            True,
            description="When true, follow historical submissions pages in addition to recent filings.",
        ),
        form: list[str] | None = Query(
            None,
            description="Optional repeated form filter, for example ?form=10-K&form=10-Q.",
        ),
    ) -> list[RecentFiling]:
        client = _get_client(request)
        return await run_in_threadpool(_collect_filings, client, cik, limit, include_history, form)

    @app.get(
        "/api/company-facts/{cik}",
        response_model=CompanyFactsResponse,
        tags=["edgar"],
        operation_id="get_company_facts",
        summary="Get XBRL company facts by CIK",
    )
    async def get_company_facts(cik: str, request: Request) -> CompanyFactsResponse:
        client = _get_client(request)
        return await run_in_threadpool(client.get_company_facts, cik)

    @app.get(
        "/api/company-concept/{cik}/{taxonomy}/{concept}",
        response_model=CompanyConceptResponse,
        tags=["edgar"],
        operation_id="get_company_concept",
        summary="Get one XBRL company concept",
    )
    async def get_company_concept(
        cik: str,
        taxonomy: str,
        concept: str,
        request: Request,
    ) -> CompanyConceptResponse:
        client = _get_client(request)
        return await run_in_threadpool(client.get_company_concept, cik, taxonomy, concept)

    @app.get(
        "/api/frame/{taxonomy}/{concept}/{unit}/{frame}",
        response_model=FrameResponse,
        tags=["edgar"],
        operation_id="get_frame",
        summary="Get one XBRL frame",
    )
    async def get_frame(
        taxonomy: str,
        concept: str,
        unit: str,
        frame: str,
        request: Request,
    ) -> FrameResponse:
        client = _get_client(request)
        return await run_in_threadpool(client.get_frame, taxonomy, concept, unit, frame)

    @app.get(
        "/api/filing-url/{cik}/{accession_number}",
        response_model=FilingUrlResponse,
        tags=["edgar"],
        operation_id="get_filing_urls",
        summary="Build SEC archive URLs for a filing",
    )
    async def get_filing_urls(
        cik: str,
        accession_number: str,
        primary_document: str | None = Query(
            None,
            description="Optional filing document name to build a direct document URL.",
        ),
    ) -> FilingUrlResponse:
        return FilingUrlResponse(
            directory_url=filing_directory_url(cik, accession_number),
            document_url=(
                filing_document_url(cik, accession_number, primary_document)
                if primary_document
                else None
            ),
        )

    mcp = FastApiMCP(
        app,
        name="edgar-client-mcp",
        description="MCP tools for the SEC EDGAR APIs served by edgar-client.",
        include_tags=["edgar"],
    )
    mcp.mount_http(mount_path=MCP_HTTP_PATH)
    mcp.mount_sse(mount_path=MCP_SSE_PATH)
    app.state.mcp = mcp

    return app


app = create_app()


def _get_client(request: Request) -> EdgarClient:
    return request.app.state.edgar_client


def _collect_filings(
    client: EdgarClient,
    cik: str,
    limit: int,
    include_history: bool,
    forms: list[str] | None,
) -> list[RecentFiling]:
    allowed_forms = {value.upper() for value in forms} if forms else None
    filings: list[RecentFiling] = []

    if include_history:
        source = client.iter_all_filings(cik)
    else:
        source = client.get_submissions(cik).filings.recent.to_records()

    for filing in source:
        if allowed_forms and (filing.form or "").upper() not in allowed_forms:
            continue
        filings.append(filing)
        if len(filings) >= limit:
            break

    return filings
