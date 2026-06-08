"""Email verification service for automated outreach."""

import logging
from typing import Optional

import requests
from requests.adapters import HTTPAdapter
from requests.exceptions import HTTPError, RequestException
from urllib3.util.retry import Retry

from config import settings
from utils.logger import LoggingHTTPAdapter
from utils.validators import is_valid_email

logger = logging.getLogger(__name__)


class EmailVerificationError(Exception):
    """Base exception for email verification failures."""


class EmailVerificationService:
    """Service for verifying work email addresses through an external API."""

    VERIFY_EMAIL_ENDPOINT = "/contacts/verify-email"
    RETRY_STRATEGY = Retry(
        total=3,
        status_forcelist=[429, 502, 503, 504],
        allowed_methods=["POST"],
        backoff_factor=0.5,
    )

    def __init__(
        self,
        api_key: str = settings.PROSPEO_API_KEY,
        base_url: str = settings.PROSPEO_BASE_URL,
        api_key_header: str = settings.PROSPEO_API_KEY_HEADER,
        api_key_prefix: str = settings.PROSPEO_API_KEY_PREFIX,
        demo_mode: bool = False,
    ) -> None:
        self.demo_mode = demo_mode
        if not self.demo_mode and not api_key:
            raise ValueError("Email verification API key is required.")

        if not self.demo_mode and not base_url:
            raise ValueError("Email verification base URL is required.")

        self.api_key = api_key or ""
        self.api_key_header = api_key_header or "X-KEY"
        self.api_key_prefix = api_key_prefix or ""
        self.base_url = base_url.rstrip("/")
        self.session = self._create_session()

    def _create_session(self) -> requests.Session:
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

    def verify_email(
        self,
        name: str,
        company_domain: str,
        linkedin_url: Optional[str] = None,
    ) -> Optional[str]:
        """Resolve a verified work email for the candidate contact."""
        if not name.strip() or not company_domain.strip():
            return None

        payload = {
            "name": name.strip(),
            "domain": company_domain.strip(),
            "linkedin": linkedin_url,
        }

        if self.demo_mode:
            logger.info(
                "Resolving email for %s at %s",
                name,
                company_domain,
            )
            candidate_local = name.lower().replace(" ", ".")
            demo_email = f"{candidate_local}@{company_domain}"
            if is_valid_email(demo_email):
                return demo_email
            return None

        url = f"{self.base_url}{self.VERIFY_EMAIL_ENDPOINT}"
        logger.info("Resolving verified email for %s at %s", name, company_domain)

        try:
            response = self.session.post(url, json=payload, timeout=15)
            self._handle_response(response)
            verified_email = (response.json().get("verified_email") or "").strip()

            if not is_valid_email(verified_email):
                logger.warning("Email verification returned invalid email for %s: %s", name, verified_email)
                return None

            return verified_email

        except RequestException as error:
            logger.exception("Email verification failed for %s", name)
            raise EmailVerificationError("A network or API error occurred during email verification.") from error

    def _handle_response(self, response: requests.Response) -> None:
        if response.status_code in (401, 403):
            logger.error("Email verification authentication failed: %s %s", response.status_code, response.text)
            raise EmailVerificationError("Email verification API authentication failed.")

        if response.status_code == 404:
            logger.error("Email verification endpoint not found: %s", response.request.url)
            raise EmailVerificationError("Email verification endpoint not found. Check base URL.")

        if response.status_code == 429:
            logger.warning("Email verification rate limit exceeded: %s", response.request.url)
            raise EmailVerificationError("Rate limit exceeded for email verification.")

        try:
            response.raise_for_status()
        except HTTPError as error:
            logger.error("Email verification response error: %s %s", response.status_code, response.text)
            raise EmailVerificationError("Email verification API responded with an error.") from error
