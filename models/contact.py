"""Contact domain model."""

from dataclasses import dataclass
from typing import Dict, Any


@dataclass
class Contact:
    """Represents a contact for email outreach."""

    name: str
    email: str
    company_name: str
    sender_email: str

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "Contact":
        """Create a Contact instance from a dictionary."""
        return cls(
            name=payload.get("name", ""),
            email=payload.get("email", ""),
            company_name=payload.get("company_name", ""),
            sender_email=payload.get("sender_email", ""),
        )
