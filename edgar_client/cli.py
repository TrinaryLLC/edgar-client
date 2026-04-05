from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from .client import EdgarClient, EdgarClientConfig, EdgarClientError


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        client = EdgarClient(_config_from_args(args))
        return args.handler(args, client)
    except EdgarClientError as exc:
        parser.exit(2, f"error: {exc}\n")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="edgar-client",
        description="Typed Python client for the SEC EDGAR APIs.",
    )
    parser.add_argument(
        "--user-agent",
        help="Declared SEC User-Agent, for example 'Example Company admin@example.com'.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        help="HTTP timeout in seconds. Defaults to EDGAR_TIMEOUT_SECONDS or 30.",
    )
    parser.add_argument(
        "--rate-limit",
        type=float,
        help="Client-side request ceiling per second. Must not exceed 10.",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        help="Retry count for transient HTTP or network errors.",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    submissions = subparsers.add_parser("submissions", help="Fetch company submissions JSON.")
    submissions.add_argument("cik", help="Company CIK, with or without leading zeros.")
    submissions.set_defaults(handler=_handle_submissions)

    filings = subparsers.add_parser(
        "filings",
        help="Fetch and flatten all filing history pages for a company.",
    )
    filings.add_argument("cik", help="Company CIK, with or without leading zeros.")
    filings.add_argument(
        "--limit",
        type=int,
        default=20,
        help="Maximum flattened filing records to print. Default: 20.",
    )
    filings.set_defaults(handler=_handle_filings)

    company_facts = subparsers.add_parser(
        "company-facts",
        help="Fetch company facts JSON from the XBRL API.",
    )
    company_facts.add_argument("cik", help="Company CIK, with or without leading zeros.")
    company_facts.set_defaults(handler=_handle_company_facts)

    company_concept = subparsers.add_parser(
        "company-concept",
        help="Fetch one company concept from the XBRL API.",
    )
    company_concept.add_argument("cik", help="Company CIK, with or without leading zeros.")
    company_concept.add_argument("taxonomy", help="Taxonomy, for example us-gaap.")
    company_concept.add_argument("concept", help="Concept tag, for example Assets.")
    company_concept.set_defaults(handler=_handle_company_concept)

    frame = subparsers.add_parser("frame", help="Fetch one XBRL frame.")
    frame.add_argument("taxonomy", help="Taxonomy, for example us-gaap.")
    frame.add_argument("concept", help="Concept tag, for example Assets.")
    frame.add_argument("unit", help="Unit of measure, for example USD or pure.")
    frame.add_argument("frame", help="Frame period, for example CY2024Q4I.")
    frame.set_defaults(handler=_handle_frame)

    bulk = subparsers.add_parser(
        "bulk-download",
        help="Download an official SEC bulk ZIP for large datasets.",
    )
    bulk.add_argument(
        "dataset",
        choices=("submissions", "companyfacts"),
        help="Bulk archive to download.",
    )
    bulk.add_argument("output", help="Destination ZIP path.")
    bulk.set_defaults(handler=_handle_bulk_download)

    serve = subparsers.add_parser(
        "serve",
        help="Run the FastAPI + MCP service.",
    )
    serve.add_argument(
        "--host",
        default=os.getenv("EDGAR_SERVICE_HOST", "127.0.0.1"),
        help="Bind host. Defaults to EDGAR_SERVICE_HOST or 127.0.0.1.",
    )
    serve.add_argument(
        "--port",
        type=int,
        default=int(os.getenv("EDGAR_SERVICE_PORT", "8000")),
        help="Bind port. Defaults to EDGAR_SERVICE_PORT or 8000.",
    )
    serve.add_argument(
        "--reload",
        action="store_true",
        help="Enable uvicorn auto-reload.",
    )
    serve.set_defaults(handler=_handle_serve)

    return parser


def _config_from_args(args: argparse.Namespace) -> EdgarClientConfig:
    env_config = EdgarClientConfig.from_env()
    return EdgarClientConfig(
        user_agent=(args.user_agent or env_config.user_agent).strip(),
        timeout_seconds=args.timeout or env_config.timeout_seconds,
        rate_limit_per_second=args.rate_limit or env_config.rate_limit_per_second,
        max_retries=args.max_retries
        if args.max_retries is not None
        else env_config.max_retries,
    )


def _handle_submissions(args: argparse.Namespace, client: EdgarClient) -> int:
    response = client.get_submissions(args.cik)
    _print_json(response.model_dump(mode="json"))
    return 0


def _handle_filings(args: argparse.Namespace, client: EdgarClient) -> int:
    flattened = []
    for filing in client.iter_all_filings(args.cik):
        flattened.append(filing.model_dump(mode="json"))
        if len(flattened) >= args.limit:
            break
    _print_json(flattened)
    return 0


def _handle_company_facts(args: argparse.Namespace, client: EdgarClient) -> int:
    response = client.get_company_facts(args.cik)
    _print_json(response.model_dump(mode="json"))
    return 0


def _handle_company_concept(args: argparse.Namespace, client: EdgarClient) -> int:
    response = client.get_company_concept(args.cik, args.taxonomy, args.concept)
    _print_json(response.model_dump(mode="json"))
    return 0


def _handle_frame(args: argparse.Namespace, client: EdgarClient) -> int:
    response = client.get_frame(args.taxonomy, args.concept, args.unit, args.frame)
    _print_json(response.model_dump(mode="json"))
    return 0


def _handle_bulk_download(args: argparse.Namespace, client: EdgarClient) -> int:
    destination = Path(args.output)
    if args.dataset == "submissions":
        written = client.download_bulk_submissions_zip(destination)
    else:
        written = client.download_bulk_companyfacts_zip(destination)
    print(written)
    return 0


def _handle_serve(args: argparse.Namespace, client: EdgarClient) -> int:
    import uvicorn

    uvicorn.run(
        "edgar_client.service:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )
    return 0


def _print_json(payload: Any) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True))
