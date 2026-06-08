"""Configuration management for the outreach pipeline."""

from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv
import os


DEFAULT_OCEAN_BASE_URL = "https://api.ocean.io/v1"
DEFAULT_OCEAN_SIMILAR_ENDPOINT = "/companies/similar"
DEFAULT_OCEAN_REQUEST_METHOD = "GET"
DEFAULT_OCEAN_API_KEY_HEADER = "Authorization"
DEFAULT_OCEAN_API_KEY_PREFIX = "Bearer "
DEFAULT_OCEAN_SEARCH_PAYLOAD = ""
DEFAULT_PROSPEO_CONTACTS_SEARCH_ENDPOINT = "/search-person"
DEFAULT_PROSPEO_API_KEY_HEADER = "X-KEY"
DEFAULT_PROSPEO_API_KEY_PREFIX = ""
DEFAULT_PROSPEO_MAX_SEARCH_ATTEMPTS = 5
DEFAULT_PROSPEO_MAX_ENRICH_ATTEMPTS = 3
DEFAULT_PROSPEO_RATE_LIMIT_RETRY_BASE_SECONDS = 5
DEFAULT_PROSPEO_SEARCH_DELAY_SECONDS = 5.0
DEFAULT_PROSPEO_ENRICH_DELAY_SECONDS = 2.0
DEFAULT_PROSPEO_SAFE_MODE = "false"
DEFAULT_BREVO_BASE_URL = "https://api.brevo.com/v3"
DEFAULT_BREVO_API_KEY_HEADER = "api-key"
DEFAULT_BREVO_SENDER_NAME = "Automated Outreach"

PROJECT_ROOT = Path(__file__).resolve().parent
ENV_PATH = PROJECT_ROOT / ".env"
load_dotenv(dotenv_path=ENV_PATH)


def _to_bool(value: str) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def _is_demo_mode() -> bool:
    """Return True when the application is in demo mode."""
    return _to_bool(os.getenv("DEMO_MODE", "false"))


def _validate_required_variables() -> None:
    """Validate that required environment variables are defined."""
    if _is_demo_mode():
        return

    required_vars = [
        "OCEAN_API_KEY",
        "PROSPEO_API_KEY",
        "PROSPEO_API_KEY_HEADER",
        "PROSPEO_BASE_URL",
        "BREVO_SENDER_EMAIL",
    ]

    missing = [name for name in required_vars if not os.getenv(name)]
    if not os.getenv("BREVO_API_KEY") and not os.getenv("BREVO_SMTP_API_KEY"):
        missing.append("BREVO_API_KEY or BREVO_SMTP_API_KEY")

    if missing:
        missing_list = ", ".join(missing)
        raise EnvironmentError(
            f"Missing required environment variables: {missing_list}. "
            "Please add them to the .env file or your environment."
        )


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from environment variables."""

    OCEAN_API_KEY: str
    PROSPEO_API_KEY: str
    BREVO_API_KEY: str
    BREVO_SENDER_EMAIL: str
    BREVO_SENDER_NAME: str
    BREVO_API_KEY_HEADER: str
    OCEAN_BASE_URL: str
    PROSPEO_BASE_URL: str
    BREVO_BASE_URL: str
    OCEAN_SIMILAR_COMPANIES_ENDPOINT: str
    OCEAN_REQUEST_METHOD: str
    OCEAN_API_KEY_HEADER: str
    OCEAN_API_KEY_PREFIX: str
    OCEAN_SEARCH_PAYLOAD: str
    PROSPEO_CONTACTS_SEARCH_ENDPOINT: str
    PROSPEO_API_KEY_HEADER: str
    PROSPEO_API_KEY_PREFIX: str
    PROSPEO_MAX_SEARCH_ATTEMPTS: int
    PROSPEO_MAX_ENRICH_ATTEMPTS: int
    PROSPEO_RATE_LIMIT_RETRY_BASE_SECONDS: float
    PROSPEO_SEARCH_DELAY_SECONDS: float
    PROSPEO_ENRICH_DELAY_SECONDS: float
    PROSPEO_SAFE_MODE: bool
    DEMO_MODE: bool


_validate_required_variables()

settings = Settings(
    OCEAN_API_KEY=os.getenv("OCEAN_API_KEY", ""),
    PROSPEO_API_KEY=os.getenv("PROSPEO_API_KEY", ""),
    BREVO_API_KEY=os.getenv("BREVO_API_KEY", "") or os.getenv("BREVO_SMTP_API_KEY", ""),
    BREVO_SENDER_EMAIL=os.getenv("BREVO_SENDER_EMAIL", ""),
    BREVO_SENDER_NAME=os.getenv("BREVO_SENDER_NAME", DEFAULT_BREVO_SENDER_NAME),
    BREVO_API_KEY_HEADER=os.getenv("BREVO_API_KEY_HEADER", DEFAULT_BREVO_API_KEY_HEADER),
    OCEAN_BASE_URL=os.getenv("OCEAN_BASE_URL", DEFAULT_OCEAN_BASE_URL),
    PROSPEO_BASE_URL=os.getenv("PROSPEO_BASE_URL", ""),
    BREVO_BASE_URL=os.getenv("BREVO_BASE_URL", DEFAULT_BREVO_BASE_URL),
    OCEAN_SIMILAR_COMPANIES_ENDPOINT=os.getenv(
        "OCEAN_SIMILAR_COMPANIES_ENDPOINT",
        DEFAULT_OCEAN_SIMILAR_ENDPOINT,
    ),
    OCEAN_REQUEST_METHOD=os.getenv(
        "OCEAN_REQUEST_METHOD",
        DEFAULT_OCEAN_REQUEST_METHOD,
    ),
    OCEAN_API_KEY_HEADER=os.getenv(
        "OCEAN_API_KEY_HEADER",
        DEFAULT_OCEAN_API_KEY_HEADER,
    ),
    OCEAN_API_KEY_PREFIX=os.getenv(
        "OCEAN_API_KEY_PREFIX",
        DEFAULT_OCEAN_API_KEY_PREFIX,
    ),
    OCEAN_SEARCH_PAYLOAD=os.getenv(
        "OCEAN_SEARCH_PAYLOAD",
        DEFAULT_OCEAN_SEARCH_PAYLOAD,
    ),
    PROSPEO_CONTACTS_SEARCH_ENDPOINT=os.getenv(
        "PROSPEO_CONTACTS_SEARCH_ENDPOINT",
        DEFAULT_PROSPEO_CONTACTS_SEARCH_ENDPOINT,
    ),
    PROSPEO_API_KEY_HEADER=os.getenv(
        "PROSPEO_API_KEY_HEADER",
        DEFAULT_PROSPEO_API_KEY_HEADER,
    ),
    PROSPEO_API_KEY_PREFIX=os.getenv(
        "PROSPEO_API_KEY_PREFIX",
        DEFAULT_PROSPEO_API_KEY_PREFIX,
    ),
    PROSPEO_MAX_SEARCH_ATTEMPTS=int(
        os.getenv(
            "PROSPEO_MAX_SEARCH_ATTEMPTS",
            str(DEFAULT_PROSPEO_MAX_SEARCH_ATTEMPTS),
        )
    ),
    PROSPEO_MAX_ENRICH_ATTEMPTS=int(
        os.getenv(
            "PROSPEO_MAX_ENRICH_ATTEMPTS",
            str(DEFAULT_PROSPEO_MAX_ENRICH_ATTEMPTS),
        )
    ),
    PROSPEO_RATE_LIMIT_RETRY_BASE_SECONDS=float(
        os.getenv(
            "PROSPEO_RATE_LIMIT_RETRY_BASE_SECONDS",
            str(DEFAULT_PROSPEO_RATE_LIMIT_RETRY_BASE_SECONDS),
        )
    ),
    PROSPEO_SEARCH_DELAY_SECONDS=float(
        os.getenv(
            "PROSPEO_SEARCH_DELAY_SECONDS",
            str(DEFAULT_PROSPEO_SEARCH_DELAY_SECONDS),
        )
    ),
    PROSPEO_ENRICH_DELAY_SECONDS=float(
        os.getenv(
            "PROSPEO_ENRICH_DELAY_SECONDS",
            str(DEFAULT_PROSPEO_ENRICH_DELAY_SECONDS),
        )
    ),
    PROSPEO_SAFE_MODE=_to_bool(
        os.getenv("PROSPEO_SAFE_MODE", DEFAULT_PROSPEO_SAFE_MODE)
    ),
    DEMO_MODE=_is_demo_mode(),
)
