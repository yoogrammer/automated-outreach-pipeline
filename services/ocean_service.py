"""Ocean.io API client for retrieving similar company domains."""

import json
import logging
from typing import List

import requests
from requests import Response
from requests.adapters import HTTPAdapter
from requests.exceptions import HTTPError, RequestException
from urllib3.util.retry import Retry

from config import settings
from utils.logger import LoggingHTTPAdapter

logger = logging.getLogger(__name__)


class OceanServiceError(Exception):
    """Base exception for OceanService failures."""


class OceanAuthenticationError(OceanServiceError):
    """Raised when the Ocean API rejects authentication."""


class OceanRateLimitError(OceanServiceError):
    """Raised when the Ocean API rate limit is exceeded."""


class OceanService:
    """Service for retrieving similar companies from the Ocean.io API."""

    RETRY_STRATEGY = Retry(
        total=3,
        status_forcelist=[429, 502, 503, 504],
        allowed_methods=["GET"],
        backoff_factor=0.5,
    )

    def __init__(
        self,
        api_key: str = settings.OCEAN_API_KEY,
        base_url: str = settings.OCEAN_BASE_URL,
        endpoint: str = settings.OCEAN_SIMILAR_COMPANIES_ENDPOINT,
        request_method: str = settings.OCEAN_REQUEST_METHOD,
        api_key_header: str = settings.OCEAN_API_KEY_HEADER,
        api_key_prefix: str = settings.OCEAN_API_KEY_PREFIX,
        search_payload: str = settings.OCEAN_SEARCH_PAYLOAD,
        demo_mode: bool = False,
    ) -> None:
        self.demo_mode = demo_mode
        if not self.demo_mode and not api_key:
            raise ValueError("Ocean API key must be provided via config or constructor.")

        self.api_key = api_key or ""
        self.base_url = base_url.rstrip("/")
        self.request_method = request_method.strip().upper()
        self.api_key_header = api_key_header.strip()
        self.api_key_prefix = api_key_prefix or ""
        self.search_payload = search_payload.strip()
        endpoint = endpoint.strip()
        self.similar_companies_endpoint = (
            endpoint if endpoint.startswith("/") else f"/{endpoint}"
        )
        self.session = requests.Session()
        self.session.headers.update(
            {
                self.api_key_header: (
                    f"{self.api_key_prefix}{self.api_key}"
                    if self.api_key_header.lower() == "authorization"
                    else self.api_key
                ),
                "Accept": "application/json",
                "Content-Type": "application/json",
            }
        )
        adapter = LoggingHTTPAdapter(max_retries=self.RETRY_STRATEGY)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)

    def get_similar_company_domains(self, seed_domain: str) -> List[str]:
        """Return similar company domains for a given seed company domain."""
        if not seed_domain:
            raise ValueError("seed_domain must be a non-empty string.")

        logger.info("Looking up similar companies for domain: %s", seed_domain)

        endpoint_url = f"{self.base_url}{self.similar_companies_endpoint}"

        try:
            if self.demo_mode:
                demo_domain = seed_domain.replace(".", "-")
                logger.info(
                    "Returning sample domains for %s", seed_domain
                )
                return [
                    f"alpha-{demo_domain}.com",
                    f"beta-{demo_domain}.io",
                    f"gamma-{demo_domain}.net",
                ]

            if self.request_method == "POST":
                response = self.session.post(
                    endpoint_url,
                    json=self._build_payload(seed_domain),
                    timeout=10,
                )
            else:
                response = self.session.get(
                    endpoint_url,
                    params={"domain": seed_domain},
                    timeout=10,
                )

            self._raise_for_status(response)
            return self._parse_domains(response)

        except OceanServiceError:
            raise
        except RequestException as error:
            logger.exception("Network failure while calling Ocean API for %s", seed_domain)
            raise OceanServiceError(
                "Network failure occurred while retrieving similar companies from Ocean API."
            ) from error

    def _build_payload(self, seed_domain: str) -> dict:
        """Build a JSON payload for Ocean POST-style searches."""
        if self.search_payload:
            try:
                body = self.search_payload.replace("{seed_domain}", seed_domain)
                return json.loads(body)
            except ValueError as error:
                logger.error(
                    "Invalid JSON in OCEAN_SEARCH_PAYLOAD: %s", self.search_payload
                )
                raise OceanServiceError(
                    "Invalid JSON template for Ocean search payload."
                ) from error

        return {"domain": seed_domain}

    def _raise_for_status(self, response: Response) -> None:
        """Inspect the HTTP response and raise a descriptive error when needed."""
        if response.status_code == 401 or response.status_code == 403:
            logger.error(
                "Ocean API authentication failed with status %s and body: %s",
                response.status_code,
                response.text,
            )
            raise OceanAuthenticationError(
                "Authentication failed for Ocean API. Verify the OCEAN_API_KEY value."
            )

        if response.status_code == 404:
            logger.error(
                "Ocean API returned 404 for URL %s. Verify OCEAN_BASE_URL and endpoint path.",
                response.request.url,
            )
            raise OceanServiceError(
                "Ocean API returned 404 Not Found. Verify the configured OCEAN_BASE_URL and endpoint.")

        if response.status_code == 429:
            logger.warning(
                "Ocean API rate limit reached with status 429. Response: %s",
                response.text,
            )
            raise OceanRateLimitError(
                "Ocean API rate limit exceeded. Retry after waiting before making further requests."
            )

        try:
            response.raise_for_status()
        except HTTPError as error:
            logger.error(
                "Ocean API returned an unexpected status code %s: %s",
                response.status_code,
                response.text,
            )
            raise OceanServiceError(
                f"Ocean API request failed with status {response.status_code}."
            ) from error

    def _parse_domains(self, response: Response) -> List[str]:
        """Parse the JSON response and extract company domains."""
        payload = response.json()
        similar_companies = payload.get("similar_companies")

        if similar_companies is None:
            similar_companies = payload.get("companies") or []

        if not similar_companies:
            logger.warning(
                "Ocean API returned no company results for domain: %s",
                response.request.url,
            )
            return []

        domains: List[str] = []
        for entry in similar_companies:
            if isinstance(entry, dict) and "company" in entry:
                company = entry.get("company") or {}
            else:
                company = entry or {}

            domain = company.get("domain")
            if isinstance(domain, str) and domain.strip():
                domains.append(domain.strip())
                continue

            # Try any nested company object fields if the main domain is missing
            if isinstance(entry, dict):
                domain = entry.get("domain")
                if isinstance(domain, str) and domain.strip():
                    domains.append(domain.strip())
                    continue

            logger.debug(
                "Skipping invalid or empty domain entry in Ocean response: %s",
                entry,
            )

        logger.info("Found %d similar domains for %s", len(domains), response.request.url)
        return domains
