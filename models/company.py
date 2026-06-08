"""Company domain model."""

from dataclasses import dataclass
from typing import Dict, Any


@dataclass
class Company:
    """Represents a company used in the outreach pipeline."""

    id: str
    name: str
    industry: str
    website: str

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "Company":
        """Create a Company instance from a dictionary."""
        return cls(
            id=payload.get("id", ""),
            name=payload.get("name", ""),
            industry=payload.get("industry", ""),
            website=payload.get("website", ""),
        )
