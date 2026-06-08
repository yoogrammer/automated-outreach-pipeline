"""Email generation utilities for automated outreach."""

from typing import Dict


def generate_outreach_email(
    company_name: str,
    recipient_name: str,
    recipient_role: str,
) -> Dict[str, str]:
    """Generate a personalized cold outreach email.

    Args:
        company_name: Name of the target company.
        recipient_name: Recipient's first name.
        recipient_role: Recipient's role or title.

    Returns:
        A dictionary containing 'subject' and 'body'.
    """
    company_name = company_name.strip()
    recipient_name = recipient_name.strip()
    recipient_role = recipient_role.strip()

    if not company_name:
        raise ValueError("company_name must be a non-empty string.")

    if not recipient_name:
        raise ValueError("recipient_name must be a non-empty string.")

    if not recipient_role:
        raise ValueError("recipient_role must be a non-empty string.")

    subject = f"Quick question about {company_name}'s {recipient_role} strategy"

    body = (
        f"Hi {recipient_name},\n\n"
        f"I was impressed by {company_name}'s recent work and wanted to ask a quick question about how your team approaches {recipient_role.lower()} priorities. "
        f"If you have a moment, I would love to share a concise idea that may support your next phase of growth.\n\n"
        "Best regards,\n"
        "[Your Name]"
    )

    return {"subject": subject, "body": body}
