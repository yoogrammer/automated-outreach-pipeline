"""Brevo email delivery service."""

import logging
from typing import Any, Dict, Optional

import requests
from requests.adapters import HTTPAdapter
from requests.exceptions import HTTPError, RequestException
from urllib3.util.retry import Retry

from config import settings
from utils.logger import LoggingHTTPAdapter
from utils.validators import is_valid_email

logger = logging.getLogger(__name__)

try:
    from brevo import Brevo
    from brevo.transactional_emails import (
        SendTransacEmailRequestSender,
        SendTransacEmailRequestToItem,
    )
except ImportError:
    Brevo = None
    SendTransacEmailRequestSender = None
    SendTransacEmailRequestToItem = None


class BrevoServiceError(Exception):
    """Base exception for Brevo email service failures."""


class BrevoRateLimitError(BrevoServiceError):
    """Raised when Brevo reports a rate limit response."""


class BrevoService:
    """Service for sending outreach emails through the Brevo API."""

    SEND_EMAIL_ENDPOINT = "/smtp/email"
    RETRY_STRATEGY = Retry(
        total=3,
        status_forcelist=[429, 502, 503, 504],
        allowed_methods=["POST"],
        backoff_factor=0.5,
    )

    def __init__(
        self,
        api_key: str = settings.BREVO_API_KEY,
        sender_email: Optional[str] = None,
        sender_name: Optional[str] = None,
        base_url: str = settings.BREVO_BASE_URL,
        demo_mode: bool = False,
    ) -> None:
        self.demo_mode = demo_mode
        if not self.demo_mode and not api_key:
            raise ValueError("Brevo API key must be provided via config or constructor.")

        self.api_key = api_key or ""
        self.base_url = base_url.rstrip("/")
        self.sender_email = sender_email or settings.BREVO_SENDER_EMAIL
        self.sender_name = sender_name or settings.BREVO_SENDER_NAME
        self.api_key_header = settings.BREVO_API_KEY_HEADER or "api-key"
        self.use_sdk = Brevo is not None

        if not self.sender_email:
            raise ValueError(
                "Brevo sender email must be provided via constructor or BREVO_SENDER_EMAIL environment variable."
            )

        if self.use_sdk:
            logger.info("Brevo SDK available: using official Brevo Python client for sends.")
            self.session = None
        else:
            self.session = self._create_session()

    def _create_session(self) -> requests.Session:
        """Create a requests session with retry behavior for transient failures."""
        session = requests.Session()
        session.headers.update(
            {
                self.api_key_header: self.api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            }
        )

        adapter = LoggingHTTPAdapter(max_retries=self.RETRY_STRATEGY)
        session.mount("https://", adapter)
        session.mount("http://", adapter)

        return session

    def send_email(
        self,
        recipient_email: str,
        recipient_name: str,
        subject: str,
        body: str,
    ) -> Dict[str, Any]:
        """Send an outreach email and return a standardized response."""
        self._validate_message(recipient_email, recipient_name, subject, body)

        if self.demo_mode:
            logger.info(
                "Sending outreach email to %s <%s>",
                recipient_name,
                recipient_email,
            )
            return {
                "success": True,
                "status_code": 200,
                "response": {
                    "message": "Email send processed.",
                    "recipient_email": recipient_email,
                },
            }

        logger.info(
            "Sending outreach email to %s <%s>",
            recipient_name,
            recipient_email,
        )

        if self.use_sdk:
            return self._send_email_with_sdk(recipient_email, recipient_name, subject, body)

        payload = self._build_payload(recipient_email, recipient_name, subject, body)
        url = f"{self.base_url}{self.SEND_EMAIL_ENDPOINT}"

        try:
            response = self.session.post(url, json=payload, timeout=15)
            self._handle_response(response)

            logger.info("Email sent successfully to %s", recipient_email)
            return {
                "success": True,
                "status_code": response.status_code,
                "response": response.json(),
            }

        except BrevoRateLimitError as error:
            logger.warning("Brevo rate limit hit while sending email: %s", error)
            return {
                "success": False,
                "status_code": 429,
                "error": str(error),
            }
        except BrevoServiceError as error:
            logger.error("Brevo service failed for %s: %s", recipient_email, error)
            return {
                "success": False,
                "status_code": getattr(error, "status_code", None),
                "error": str(error),
            }
        except RequestException as error:
            logger.exception("Network error while sending email to %s", recipient_email)
            return {
                "success": False,
                "status_code": None,
                "error": "A network error occurred while sending the email.",
            }

    def _validate_message(
        self,
        recipient_email: str,
        recipient_name: str,
        subject: str,
        body: str,
    ) -> None:
        """Validate the email payload before sending."""
        if not is_valid_email(recipient_email):
            logger.error("Invalid recipient email address: %s", recipient_email)
            raise BrevoServiceError(f"Invalid recipient email: {recipient_email}")

        if not recipient_name.strip():
            logger.error("Recipient name is required.")
            raise BrevoServiceError("Recipient name must not be empty.")

        if not subject.strip():
            logger.error("Email subject is required.")
            raise BrevoServiceError("Email subject must not be empty.")

        if not body.strip():
            logger.error("Email body is required.")
            raise BrevoServiceError("Email body must not be empty.")

    def _build_payload(
        self,
        recipient_email: str,
        recipient_name: str,
        subject: str,
        body: str,
    ) -> Dict[str, Any]:
        """Build the Brevo request payload for sending an email."""
        return {
            "sender": {"email": self.sender_email},
            "to": [{"email": recipient_email, "name": recipient_name}],
            "subject": subject,
            "htmlContent": body,
        }

    def _send_email_with_sdk(
        self,
        recipient_email: str,
        recipient_name: str,
        subject: str,
        body: str,
    ) -> Dict[str, Any]:
        """Send email using the official Brevo Python SDK."""
        if Brevo is None:
            raise BrevoServiceError(
                "Brevo SDK is not installed. Install the brevo package or fall back to HTTP mode."
            )

        client = Brevo(api_key=self.api_key)
        sender = SendTransacEmailRequestSender(
            name=self.sender_name,
            email=self.sender_email,
        )
        to_item = SendTransacEmailRequestToItem(
            email=recipient_email,
            name=recipient_name,
        )

        response = client.transactional_emails.send_transac_email(
            subject=subject,
            html_content=body,
            sender=sender,
            to=[to_item],
        )

        message_id = getattr(response, "message_id", None)
        logger.info("Email sent successfully to %s with message_id=%s", recipient_email, message_id)
        return {
            "success": True,
            "status_code": getattr(response, "status_code", None),
            "response": {
                "message": "Email sent via Brevo SDK.",
                "message_id": message_id,
            },
        }

    def _handle_response(self, response: requests.Response) -> None:
        """Raise detailed exceptions for Brevo API response failures."""
        if response.status_code in (401, 403):
            logger.error(
                "Brevo authentication failed: status=%s response=%s",
                response.status_code,
                response.text,
            )
            raise BrevoServiceError(
                "Brevo authentication failed. Verify the BREVO_API_KEY value."
            )

        if response.status_code == 404:
            logger.error(
                "Brevo API returned 404 for URL %s. Verify BREVO_BASE_URL and endpoint path.",
                response.request.url,
            )
            exception = BrevoServiceError(
                "Brevo API returned 404 Not Found. Verify the configured BREVO_BASE_URL and endpoint."
            )
            setattr(exception, "status_code", response.status_code)
            raise exception

        if response.status_code == 429:
            logger.warning(
                "Brevo rate limit exceeded: url=%s response=%s",
                response.request.url,
                response.text,
            )
            raise BrevoRateLimitError(
                "Brevo API rate limit exceeded. Retry after delay."
            )

        try:
            response.raise_for_status()
        except HTTPError as error:
            logger.error(
                "Brevo API returned error status %s: %s",
                response.status_code,
                response.text,
            )
            exception = BrevoServiceError(
                "Brevo API request failed. See logs for details."
            )
            setattr(exception, "status_code", response.status_code)
            raise exception from error
