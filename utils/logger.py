"""Logging utilities for the Automated Outreach Pipeline."""

import json
import logging
import logging.handlers
from pathlib import Path
from typing import Optional

from requests import PreparedRequest, Response
from requests.adapters import HTTPAdapter
from requests.exceptions import RequestException
from urllib3 import Retry


LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = LOG_DIR / "app.log"


def setup_logger(name: str) -> logging.Logger:
    """Create a configured logger with console and file handlers."""
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)

    if not root_logger.handlers:
        formatter = logging.Formatter(
            "%(asctime)s %(levelname)s [%(name)s] %(message)s"
        )

        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        root_logger.addHandler(console_handler)

        file_handler = logging.handlers.RotatingFileHandler(
            LOG_FILE,
            maxBytes=5_000_000,
            backupCount=5,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)

    return logging.getLogger(name)


def _dump_request_body(request: PreparedRequest) -> Optional[str]:
    if not request.body:
        return None

    try:
        return json.dumps(json.loads(request.body), indent=2)
    except (TypeError, ValueError):
        return str(request.body)


def log_api_request(request: PreparedRequest) -> None:
    """Log outgoing API request metadata."""
    logger = logging.getLogger("api.request")
    logger.info("API request: %s %s", request.method, request.url)
    logger.debug("Request headers: %s", dict(request.headers))

    body = _dump_request_body(request)
    if body:
        logger.debug("Request body: %s", body)


def log_api_response(response: Response) -> None:
    """Log API response metadata."""
    logger = logging.getLogger("api.response")
    logger.info(
        "API response: %s %s -> %s",
        response.request.method,
        response.request.url,
        response.status_code,
    )
    logger.debug("Response headers: %s", dict(response.headers))

    text = response.text
    if text:
        logger.debug("Response body: %s", text)


class LoggingHTTPAdapter(HTTPAdapter):
    """HTTP adapter that logs request/response and retry behavior."""

    def send(self, request: PreparedRequest, **kwargs) -> Response:
        log_api_request(request)
        retries = kwargs.get("retries")

        if isinstance(retries, Retry):
            logging.getLogger("api.retry").info(
                "Using retry strategy: total=%s backoff_factor=%s",
                retries.total,
                retries.backoff_factor,
            )

        try:
            response = super().send(request, **kwargs)
            log_api_response(response)
            return response
        except RequestException as error:
            logger = logging.getLogger("api.failure")
            logger.exception(
                "API request failed: %s %s", request.method, request.url
            )
            raise
