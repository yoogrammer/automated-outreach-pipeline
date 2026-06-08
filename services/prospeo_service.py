"""Prospeo API integration service."""

import logging
import time
from typing import Dict, List, Optional, Set

import requests
from requests.adapters import HTTPAdapter
from requests.exceptions import HTTPError, RequestException
from urllib3.util.retry import Retry

from config import settings
from utils.logger import LoggingHTTPAdapter
from utils.validators import is_valid_email

logger = logging.getLogger(__name__)


class ProspeoServiceError(Exception):
    """Base exception for ProspeoService failures."""


class ProspeoService:
    """Service for finding decision makers using the Prospeo API."""

    DECISION_MAKER_TITLES = ["CEO", "CTO", "FOUNDER", "VP ENGINEERING"]
    MAX_ENRICHMENTS_PER_COMPANY = 2
    MAX_SEARCH_ATTEMPTS = 4
    MAX_ENRICH_ATTEMPTS = 3
    RATE_LIMIT_RETRY_BASE_SECONDS = 3
    SEARCH_DELAY_SECONDS = 3
    ENRICH_DELAY_SECONDS = 1.5
    SAFE_MODE_DELAY_MULTIPLIER = 2
    RETRY_STRATEGY = Retry(
        total=5,
        status_forcelist=[502, 503, 504],
        allowed_methods=["GET", "POST"],
        backoff_factor=0.5,
        raise_on_status=False,
        respect_retry_after_header=True,
    )
    VERIFY_EMAIL_ENDPOINT = "/contacts/verify-email"
    ENRICH_PERSON_ENDPOINT = "/enrich-person"

    def __init__(
        self,
        api_key: str = settings.PROSPEO_API_KEY,
        base_url: str = settings.PROSPEO_BASE_URL,
        endpoint: str = settings.PROSPEO_CONTACTS_SEARCH_ENDPOINT,
        api_key_header: str = settings.PROSPEO_API_KEY_HEADER,
        api_key_prefix: str = settings.PROSPEO_API_KEY_PREFIX,
        safe_mode: bool = False,
        demo_mode: bool = False,
        max_search_attempts: int = settings.PROSPEO_MAX_SEARCH_ATTEMPTS,
        max_enrich_attempts: int = settings.PROSPEO_MAX_ENRICH_ATTEMPTS,
        rate_limit_retry_base_seconds: float = settings.PROSPEO_RATE_LIMIT_RETRY_BASE_SECONDS,
        search_delay_seconds: float = settings.PROSPEO_SEARCH_DELAY_SECONDS,
        enrich_delay_seconds: float = settings.PROSPEO_ENRICH_DELAY_SECONDS,
    ) -> None:
        self.demo_mode = demo_mode
        if not self.demo_mode and not api_key:
            raise ValueError("Prospeo API key must be provided via config or constructor.")

        self.api_key = api_key or ""
        self.api_key_header = api_key_header or "X-KEY"
        self.api_key_prefix = api_key_prefix or ""
        self.base_url = base_url.rstrip("/")
        endpoint = endpoint.strip()
        self.search_endpoint = endpoint if endpoint.startswith("/") else f"/{endpoint}"
        self.safe_mode = safe_mode
        self.max_search_attempts = max_search_attempts
        self.max_enrich_attempts = max_enrich_attempts
        self.rate_limit_retry_base_seconds = rate_limit_retry_base_seconds
        self.search_delay_seconds = search_delay_seconds
        self.enrich_delay_seconds = enrich_delay_seconds
        self.session = self._create_session()

    def _create_session(self) -> requests.Session:
        """Create a requests session configured for retries."""
        session = requests.Session()
        session.headers.update(
            {
                self.api_key_header: f"{self.api_key_prefix}{self.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            }
        )
        adapter = LoggingHTTPAdapter(max_retries=self.RETRY_STRATEGY)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        return session

    def _build_search_payload(self, company_domain: str) -> dict:
        """Build the Prospeo Search Person request payload."""
        return {
            "page": 1,
            "filters": {
                "company": {
                    "websites": {
                        "include": [company_domain],
                    }
                },
                "person_job_title": {
                    "include": self.DECISION_MAKER_TITLES,
                },
            },
        }

    def _post_with_rate_limit_retry(
        self,
        url: str,
        payload: dict,
        timeout: int,
        max_attempts: int,
    ) -> requests.Response:
        backoff = self.rate_limit_retry_base_seconds
        if self.safe_mode:
            backoff *= self.SAFE_MODE_DELAY_MULTIPLIER

        for attempt in range(1, max_attempts + 1):
            try:
                response = self.session.post(url, json=payload, timeout=timeout)
            except RequestException as error:
                logger.warning(
                    "Prospeo request error on %s (attempt %d/%d): %s",
                    url,
                    attempt,
                    max_attempts,
                    error,
                )
                if attempt == max_attempts:
                    raise ProspeoServiceError(
                        "Prospeo request failed after retrying due to network issues."
                    ) from error
                time.sleep(backoff)
                backoff *= 2
                continue

            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After")
                wait_seconds = int(retry_after) if retry_after and retry_after.isdigit() else backoff
                if self.safe_mode:
                    wait_seconds = max(
                        wait_seconds,
                        self.rate_limit_retry_base_seconds * self.SAFE_MODE_DELAY_MULTIPLIER,
                    )
                logger.warning(
                    "Prospeo rate limited on %s (attempt %d/%d). Waiting %s seconds.",
                    url,
                    attempt,
                    max_attempts,
                    wait_seconds,
                )
                if attempt == max_attempts:
                    self._handle_response(response)
                time.sleep(wait_seconds)
                backoff *= 2
                continue

            self._handle_response(response)
            return response

        raise ProspeoServiceError(
            "Prospeo API rate limit reached after retrying the request."
        )

    def _search_people(self, company_domain: str) -> dict:
        url = f"{self.base_url}{self.search_endpoint}"
        payload = self._build_search_payload(company_domain)
        response = self._post_with_rate_limit_retry(
            url,
            payload,
            timeout=15,
            max_attempts=self.max_search_attempts,
        )
        delay = self.search_delay_seconds * (
            self.SAFE_MODE_DELAY_MULTIPLIER if self.safe_mode else 1
        )
        time.sleep(delay)
        return response.json()

    def _enrich_person(self, person_id: str) -> dict:
        url = f"{self.base_url}{self.ENRICH_PERSON_ENDPOINT}"
        payload = {
            "only_verified_email": False,
            "enrich_mobile": False,
            "data": {"person_id": person_id},
        }
        response = self._post_with_rate_limit_retry(
            url,
            payload,
            timeout=15,
            max_attempts=self.max_enrich_attempts,
        )
        delay = self.enrich_delay_seconds * (
            self.SAFE_MODE_DELAY_MULTIPLIER if self.safe_mode else 1
        )
        time.sleep(delay)
        return response.json()

    def find_decision_makers(self, company_domain: str) -> List[Dict[str, str]]:
        """Return verified decision makers for a company domain."""
        if not company_domain or not company_domain.strip():
            raise ValueError("company_domain must be a non-empty string.")

        company_domain = company_domain.strip()
        logger.info("Searching for decision makers at company domain: %s", company_domain)

        try:
            if self.demo_mode:
                logger.info("Returning sample decision makers for %s", company_domain)
                sanitized = company_domain.replace("!", "").replace("@", "").replace(".", "-")
                return [
                    {
                        "name": "Avery Johnson",
                        "title": "Chief Technology Officer",
                        "linkedin": f"https://linkedin.com/in/avery-{sanitized}",
                        "email": f"avery.johnson@{company_domain}",
                    },
                    {
                        "name": "Jordan Lee",
                        "title": "Founder",
                        "linkedin": f"https://linkedin.com/in/jordan-{sanitized}",
                        "email": f"jordan.lee@{company_domain}",
                    },
                ]

            search_response = self._search_people(company_domain)
            candidates = self._extract_people_from_search(search_response)

            if not candidates:
                logger.info("No search candidates found for %s", company_domain)
                return []

            logger.info(
                "Returning %d decision makers for %s",
                len(decision_makers),
                company_domain,
            )
            return decision_makers

        except ProspeoServiceError:
            raise
        except RequestException as error:
            logger.exception(
                "Network failure while searching decision makers for %s",
                company_domain,
            )
            raise ProspeoServiceError(
                "A network error occurred while communicating with the Prospeo API."
            ) from error

    def _extract_people_from_search(self, payload: dict) -> List[Dict[str, str]]:
        results = payload.get("results") or []
        people: List[Dict[str, str]] = []

        for item in results:
            person = item.get("person") or {}
            person_id = person.get("person_id")
            title = (person.get("current_job_title") or person.get("title") or "").strip()
            full_name = (person.get("full_name") or "").strip()

            if not person_id or not full_name:
                logger.debug("Skipping search result with missing person id or name: %s", item)
                continue

            if not self._is_target_title(title):
                logger.debug("Skipping person with non-target title: %s", title)
                continue

            people.append({"person_id": person_id, "name": full_name, "title": title})

        return people

    def _extract_enriched_contact(self, payload: dict) -> Optional[Dict[str, str]]:
        person = payload.get("person") or {}
        company = payload.get("company") or {}
        email_info = person.get("email") or {}
        email = (email_info.get("email") or "").strip()
        name = (person.get("full_name") or f"{person.get('first_name', '').strip()} {person.get('last_name', '').strip()}").strip()
        title = (person.get("current_job_title") or "").strip()
        company_name = (company.get("name") or "").strip()
        company_website = (company.get("website") or "").strip()

        if not email or not is_valid_email(email):
            logger.debug("Enrich person returned invalid email for person_id %s: %s", person.get("person_id"), email)
            return None

        return {
            "name": name,
            "title": title,
            "linkedin": (person.get("linkedin_url") or "").strip(),
            "email": email,
            "company_name": company_name,
            "company_website": company_website,
        }

    def _handle_response(self, response: requests.Response) -> None:
        """Validate the API response and raise descriptive errors."""
        if response.status_code in (401, 403):
            logger.error(
                "Prospeo API authentication failed: status=%s response=%s",
                response.status_code,
                response.text,
            )
            raise ProspeoServiceError(
                "Prospeo authentication failed. Check the PROSPEO_API_KEY value."
            )

        if response.status_code == 404:
            logger.error(
                "Prospeo API returned 404 for URL %s. Verify PROSPEO_BASE_URL and endpoint path.",
                response.request.url,
            )
            raise ProspeoServiceError(
                "Prospeo API returned 404 Not Found. Verify the configured PROSPEO_BASE_URL and endpoint."
            )

        if response.status_code == 429:
            logger.warning(
                "Prospeo rate limit exceeded for request: %s",
                response.request.url,
            )
            raise ProspeoServiceError(
                "Prospeo API rate limit reached. Retry after a short delay."
            )

        try:
            response.raise_for_status()
        except HTTPError as error:
            logger.error(
                "Prospeo API returned error status %s: %s",
                response.status_code,
                response.text,
            )
            raise ProspeoServiceError(
                "Prospeo API request failed. See logs for details."
            ) from error

    def _extract_decision_makers(self, payload: dict) -> List[Dict[str, str]]:
        """Parse the Prospeo API payload and return decision maker records."""
        contacts = payload.get("contacts") or []

        if not contacts:
            logger.warning("Prospeo returned no contacts for the current request.")
            return []

        decision_makers: List[Dict[str, str]] = []
        for contact in contacts:
            title = (contact.get("title") or "").strip()
            if not self._is_target_title(title):
                logger.debug("Skipping contact with non-target title: %s", contact)
                continue

            name = (contact.get("name") or "").strip()
            linkedin = (contact.get("linkedin") or "").strip()
            email = (contact.get("email") or "").strip()

            if not name:
                logger.debug("Skipping contact with missing name: %s", contact)
                continue

            decision_makers.append(
                {
                    "name": name,
                    "title": title,
                    "linkedin": linkedin,
                    "email": email,
                }
            )

        return decision_makers

    def _is_target_title(self, title: str) -> bool:
        """Return True when the contact title matches a target decision-maker role."""
        normalized_title = title.upper()
        return any(expected in normalized_title for expected in self.DECISION_MAKER_TITLES)
