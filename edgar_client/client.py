from __future__ import annotations

import gzip
import json
import os
import threading
import time
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from .models import (
    CompanyConceptResponse,
    CompanyFactsResponse,
    RecentFiling,
    SubmissionHistoryPage,
    SubmissionResponse,
    FrameResponse,
)

DATA_SEC_BASE_URL = "https://data.sec.gov"
SEC_ARCHIVES_BASE_URL = "https://www.sec.gov/Archives/edgar/daily-index"
DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_RATE_LIMIT_PER_SECOND = 8.0
SEC_MAX_REQUESTS_PER_SECOND = 10.0
DEFAULT_MAX_RETRIES = 3
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class EdgarClientError(RuntimeError):
    pass


@dataclass(slots=True, frozen=True)
class EdgarClientConfig:
    user_agent: str
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
    rate_limit_per_second: float = DEFAULT_RATE_LIMIT_PER_SECOND
    max_retries: int = DEFAULT_MAX_RETRIES

    @classmethod
    def from_env(cls) -> "EdgarClientConfig":
        user_agent = os.getenv("EDGAR_USER_AGENT", "").strip()
        timeout_seconds = float(
            os.getenv("EDGAR_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS))
        )
        rate_limit = float(
            os.getenv("EDGAR_RATE_LIMIT_PER_SECOND", str(DEFAULT_RATE_LIMIT_PER_SECOND))
        )
        max_retries = int(os.getenv("EDGAR_MAX_RETRIES", str(DEFAULT_MAX_RETRIES)))
        return cls(
            user_agent=user_agent,
            timeout_seconds=timeout_seconds,
            rate_limit_per_second=rate_limit,
            max_retries=max_retries,
        )


class EdgarClient:
    def __init__(self, config: EdgarClientConfig) -> None:
        if not config.user_agent:
            raise EdgarClientError(
                "SEC programmatic access requires a declared User-Agent. "
                "Set EDGAR_USER_AGENT to something like "
                "'Example Company admin@example.com'."
            )
        if config.rate_limit_per_second <= 0:
            raise EdgarClientError("rate_limit_per_second must be greater than zero.")
        if config.rate_limit_per_second > SEC_MAX_REQUESTS_PER_SECOND:
            raise EdgarClientError(
                f"SEC guidance caps automated access at {SEC_MAX_REQUESTS_PER_SECOND:g} "
                "requests per second. Lower the configured rate limit."
            )
        if config.timeout_seconds <= 0:
            raise EdgarClientError("timeout_seconds must be greater than zero.")
        if config.max_retries < 0:
            raise EdgarClientError("max_retries must be zero or greater.")

        self.config = config
        self._next_request_at = 0.0
        self._rate_limit_lock = threading.Lock()

    @classmethod
    def from_env(cls) -> "EdgarClient":
        return cls(EdgarClientConfig.from_env())

    def get_submissions(self, cik: int | str) -> SubmissionResponse:
        cik_value = normalize_cik(cik)
        payload = self._get_json(f"/submissions/CIK{cik_value}.json")
        return SubmissionResponse.model_validate(payload)

    def get_submission_history_page(self, page_name: str) -> SubmissionHistoryPage:
        payload = self._get_json(f"/submissions/{page_name}")
        return SubmissionHistoryPage.model_validate(payload)

    def iter_all_filings(self, cik: int | str) -> Iterator[RecentFiling]:
        submissions = self.get_submissions(cik)
        yield from submissions.filings.recent.to_records()
        for page in submissions.filings.files:
            history = self.get_submission_history_page(page.name)
            yield from history.to_records()

    def get_company_facts(self, cik: int | str) -> CompanyFactsResponse:
        cik_value = normalize_cik(cik)
        payload = self._get_json(f"/api/xbrl/companyfacts/CIK{cik_value}.json")
        return CompanyFactsResponse.model_validate(payload)

    def get_company_concept(
        self,
        cik: int | str,
        taxonomy: str,
        concept: str,
    ) -> CompanyConceptResponse:
        cik_value = normalize_cik(cik)
        taxonomy_value = quote(taxonomy, safe="")
        concept_value = quote(concept, safe="")
        payload = self._get_json(
            f"/api/xbrl/companyconcept/CIK{cik_value}/{taxonomy_value}/{concept_value}.json"
        )
        return CompanyConceptResponse.model_validate(payload)

    def get_frame(
        self,
        taxonomy: str,
        concept: str,
        unit: str,
        frame: str,
    ) -> FrameResponse:
        taxonomy_value = quote(taxonomy, safe="")
        concept_value = quote(concept, safe="")
        unit_value = quote(unit, safe="")
        frame_value = quote(frame, safe="")
        payload = self._get_json(
            f"/api/xbrl/frames/{taxonomy_value}/{concept_value}/{unit_value}/{frame_value}.json"
        )
        return FrameResponse.model_validate(payload)

    def download_bulk_submissions_zip(self, destination: str | Path) -> Path:
        return self._download_to_path(
            f"{SEC_ARCHIVES_BASE_URL}/bulkdata/submissions.zip",
            destination,
        )

    def download_bulk_companyfacts_zip(self, destination: str | Path) -> Path:
        return self._download_to_path(
            f"{SEC_ARCHIVES_BASE_URL}/xbrl/companyfacts.zip",
            destination,
        )

    def _get_json(self, path: str) -> Any:
        url = f"{DATA_SEC_BASE_URL}{path}"
        payload = self._request_bytes(url)
        return json.loads(payload.decode("utf-8"))

    def _download_to_path(self, url: str, destination: str | Path) -> Path:
        destination_path = Path(destination)
        destination_path.parent.mkdir(parents=True, exist_ok=True)
        payload = self._request_bytes(url)
        destination_path.write_bytes(payload)
        return destination_path

    def _request_bytes(self, url: str) -> bytes:
        last_error: Exception | None = None
        for attempt in range(self.config.max_retries + 1):
            self._wait_for_turn()
            request = Request(url, headers=self._headers())
            try:
                with urlopen(request, timeout=self.config.timeout_seconds) as response:
                    body = response.read()
                    return _decode_body(body, response.headers.get("Content-Encoding"))
            except HTTPError as exc:
                last_error = exc
                if exc.code == 403:
                    raise EdgarClientError(
                        "SEC returned HTTP 403. Confirm your User-Agent is declared, "
                        "your request rate is low enough, and your IP has not been "
                        "temporarily limited."
                    ) from exc
                if exc.code not in RETRYABLE_STATUS_CODES or attempt >= self.config.max_retries:
                    raise EdgarClientError(
                        f"SEC request failed with HTTP {exc.code} for {url}."
                    ) from exc
                time.sleep(_retry_delay(attempt, exc.headers.get("Retry-After")))
            except URLError as exc:
                last_error = exc
                if attempt >= self.config.max_retries:
                    raise EdgarClientError(f"SEC request failed for {url}: {exc}") from exc
                time.sleep(_retry_delay(attempt, None))

        raise EdgarClientError(f"SEC request failed for {url}: {last_error}")

    def _headers(self) -> dict[str, str]:
        return {
            "User-Agent": self.config.user_agent,
            "Accept": "application/json, application/zip",
            "Accept-Encoding": "gzip, deflate",
        }

    def _wait_for_turn(self) -> None:
        with self._rate_limit_lock:
            now = time.monotonic()
            sleep_for = self._next_request_at - now
            if sleep_for > 0:
                time.sleep(sleep_for)
                now = time.monotonic()
            self._next_request_at = now + (1.0 / self.config.rate_limit_per_second)


def normalize_cik(cik: int | str) -> str:
    cik_text = str(cik).strip()
    if not cik_text.isdigit():
        raise EdgarClientError("CIK must contain only digits.")
    if len(cik_text) > 10:
        raise EdgarClientError("CIK cannot be longer than 10 digits.")
    return cik_text.zfill(10)


def filing_directory_url(cik: int | str, accession_number: str) -> str:
    cik_text = str(int(str(cik).strip()))
    accession_without_dashes = accession_number.replace("-", "")
    return (
        f"https://www.sec.gov/Archives/edgar/data/"
        f"{cik_text}/{accession_without_dashes}/"
    )


def filing_document_url(
    cik: int | str,
    accession_number: str,
    primary_document: str,
) -> str:
    return f"{filing_directory_url(cik, accession_number)}{primary_document}"


def _decode_body(payload: bytes, content_encoding: str | None) -> bytes:
    if not content_encoding:
        return payload

    encoding = content_encoding.lower().strip()
    if encoding == "gzip":
        return gzip.decompress(payload)
    if encoding == "deflate":
        return zlib.decompress(payload)
    return payload


def _retry_delay(attempt: int, retry_after: str | None) -> float:
    if retry_after:
        try:
            seconds = float(retry_after)
        except ValueError:
            seconds = 0.0
        if seconds > 0:
            return seconds
    return min(2**attempt, 8.0)
