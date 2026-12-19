"""Lightweight HTTP JSON client using Python's standard library with retry and backoff."""

from __future__ import annotations

import gzip
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional, Tuple


class HTTPError(RuntimeError):
    """Raised when an HTTP request fails after retries."""

    def __init__(self, status_code: int, message: str, body: str = "") -> None:
        super().__init__(f"HTTP {status_code}: {message}")
        self.status_code = status_code
        self.body = body


class HttpClient:
    """Stdlib-only HTTP client with automatic JSON parsing, gzip handling, and retry."""

    def __init__(
        self,
        timeout: int = 45,
        max_retries: int = 3,
        backoff_seconds: float = 2.0,
        user_agent: str = "HotelReviewerTR/1.0 (+research-dataset-collector)",
    ) -> None:
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self.user_agent = user_agent

    def request_json(
        self,
        method: str,
        url: str,
        *,
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        json_body: Optional[Dict[str, Any]] = None,
    ) -> Tuple[int, Any]:
        """Execute an HTTP request and decode the JSON response."""
        full_url = url
        if params:
            cleaned_params = {k: v for k, v in params.items() if v is not None and v != ""}
            query_str = urllib.parse.urlencode(cleaned_params, doseq=True)
            sep = "&" if "?" in full_url else "?"
            full_url = f"{full_url}{sep}{query_str}"

        req_headers = {
            "User-Agent": self.user_agent,
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
        }
        if headers:
            req_headers.update(headers)

        data_bytes: Optional[bytes] = None
        if json_body is not None:
            data_bytes = json.dumps(json_body, ensure_ascii=False).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json; charset=utf-8")

        last_err: Optional[Exception] = None
        for attempt in range(1, self.max_retries + 1):
            req = urllib.request.Request(
                full_url,
                data=data_bytes,
                headers=req_headers,
                method=method.upper(),
            )
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    status = resp.getcode()
                    raw = resp.read()
                    if resp.headers.get("Content-Encoding", "").lower() == "gzip":
                        raw = gzip.decompress(raw)
                    text = raw.decode("utf-8", errors="replace")
                    return status, json.loads(text) if text.strip() else {}
            except urllib.error.HTTPError as exc:
                raw_body = ""
                try:
                    body_bytes = exc.read()
                    if exc.headers and exc.headers.get("Content-Encoding", "").lower() == "gzip":
                        body_bytes = gzip.decompress(body_bytes)
                    raw_body = body_bytes.decode("utf-8", errors="replace")
                except Exception:
                    pass

                # Retry only on transient rate-limit / server errors
                if exc.code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                    time.sleep(self.backoff_seconds * attempt)
                    last_err = HTTPError(exc.code, exc.reason, raw_body)
                    continue
                raise HTTPError(exc.code, str(exc.reason), raw_body) from exc
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                last_err = exc
                if attempt < self.max_retries:
                    time.sleep(self.backoff_seconds * attempt)
                    continue
                raise RuntimeError(f"Request failed for {url}: {exc}") from exc

        raise RuntimeError(f"Request failed for {url}: {last_err}")

    def get_json(
        self,
        url: str,
        *,
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Any:
        _, payload = self.request_json("GET", url, params=params, headers=headers)
        return payload

    def post_json(
        self,
        url: str,
        *,
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        json_body: Optional[Dict[str, Any]] = None,
    ) -> Any:
        _, payload = self.request_json("POST", url, params=params, headers=headers, json_body=json_body)
        return payload
