"""Entry point for the Automated Outreach Pipeline application."""

import argparse
import sys
import time
from typing import Dict, List

from services.brevo_service import BrevoService
from services.email_verification_service import EmailVerificationService
from services.ocean_service import OceanService
from services.prospeo_service import ProspeoService
from utils.email_generator import generate_outreach_email
from utils.logger import setup_logger
from utils.validators import is_valid_email
from config import settings

logger = setup_logger(__name__)


def format_company_name(domain: str) -> str:
    """Convert a company domain into a readable company name."""
    domain = domain.lower().strip()
    if not domain:
        return ""

    domain = domain.split("/")[0]
    parts = domain.split(".")
    base = parts[0] if parts else domain
    words = [word.capitalize() for word in base.replace("-", " ").split() if word]
    return " ".join(words) or base.capitalize()


def prompt_user_confirmation() -> bool:
    """Ask the user whether to proceed with sending emails."""
    reply = input("Proceed with sending? (Y/N): ").strip().lower()
    return reply == "y"


def parse_arguments() -> argparse.Namespace:
    """Parse command-line arguments for the outreach pipeline."""
    parser = argparse.ArgumentParser(description="Automated Outreach Pipeline")
    parser.add_argument("seed_domain", help="Seed company domain to run the pipeline")
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Skip the manual send confirmation and proceed automatically",
    )
    parser.add_argument(
        "--max-domains",
        type=int,
        default=3,
        help="Limit the number of similar companies processed to avoid throttling",
    )
    parser.add_argument(
        "--safe-mode",
        action="store_true",
        help="Enable extra Prospeo pacing to avoid rate limit retries",
    )
    parser.add_argument(
        "--sample-data",
        action="store_true",
        help="Use sample company and contact results instead of real API calls",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate the email send step instead of actually sending through Brevo",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--demo-contacts",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--demo-send",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--recipient-emails",
        type=str,
        help="Comma-separated real email addresses to send outreach to, overriding contact emails",
    )
    return parser.parse_args()


def collect_decision_makers(similar_domains: List[str], prospeo_service: ProspeoService) -> List[Dict[str, str]]:
    """Collect decision makers for each similar company domain."""
    raw_contacts: List[Dict[str, str]] = []

    for domain in similar_domains:
        logger.info("Retrieving decision makers for %s", domain)
        try:
            contacts = prospeo_service.find_decision_makers(domain)
        except Exception as error:
            logger.error("Failed to retrieve contacts for %s: %s", domain, error)
            logger.info("Pausing before next company lookup to respect API rate limits.")
            time.sleep(5)
            continue

        for contact in contacts:
            raw_contacts.append(
                {
                    "company_domain": domain,
                    "company_name": format_company_name(domain),
                    "name": contact["name"],
                    "title": contact["title"],
                    "linkedin": contact.get("linkedin", ""),
                    "candidate_email": contact.get("email", ""),
                }
            )

        logger.info("Waiting %s seconds before the next company to avoid API throttling.", 5)
        time.sleep(5)

    return raw_contacts


def verify_contact_emails(
    raw_contacts: List[Dict[str, str]],
    verification_service: EmailVerificationService,
) -> List[Dict[str, str]]:
    """Verify work emails for decision makers and remove duplicates."""
    verified_contacts: List[Dict[str, str]] = []
    seen_emails = set()

    for contact in raw_contacts:
        email = contact.get("candidate_email")

        if not email or not is_valid_email(email):
            try:
                email = verification_service.verify_email(
                    name=contact["name"],
                    company_domain=contact["company_domain"],
                    linkedin_url=contact.get("linkedin"),
                )
            except Exception as error:
                logger.error(
                    "Email verification failed for %s at %s: %s",
                    contact["name"],
                    contact["company_domain"],
                    error,
                )
                email = None

        if not email or not is_valid_email(email):
            logger.warning(
                "Skipping contact with invalid email: %s @ %s",
                contact["name"],
                contact["company_domain"],
            )
            continue

        normalized_email = email.lower()
        if normalized_email in seen_emails:
            logger.debug("Skipping duplicate email: %s", email)
            continue

        seen_emails.add(normalized_email)
        verified_contacts.append(
            {
                "company_domain": contact["company_domain"],
                "company_name": contact["company_name"],
                "name": contact["name"],
                "title": contact["title"],
                "email": email,
            }
        )

    return verified_contacts


def build_email_payloads(contacts: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """Build personalized email content for each verified contact."""
    email_payloads: List[Dict[str, str]] = []

    for contact in contacts:
        subject_body = generate_outreach_email(
            company_name=contact["company_name"],
            recipient_name=contact["name"],
            recipient_role=contact["title"],
        )

        email_payloads.append(
            {
                "recipient_email": contact["email"],
                "recipient_name": contact["name"],
                "recipient_title": contact["title"],
                "subject": subject_body["subject"],
                "body": subject_body["body"],
                "company_domain": contact["company_domain"],
                "company_name": contact["company_name"],
            }
        )

    return email_payloads


def apply_recipient_overrides(
    email_payloads: List[Dict[str, str]],
    recipient_emails: str,
) -> List[Dict[str, str]]:
    """Override payload recipient emails with the provided comma-separated list."""
    recipients = [email.strip() for email in recipient_emails.split(",") if email.strip()]

    if not recipients:
        raise ValueError("--recipient-emails must include at least one valid email address.")

    invalid = [email for email in recipients if not is_valid_email(email)]
    if invalid:
        raise ValueError(f"Invalid recipient email addresses: {', '.join(invalid)}")

    if not email_payloads:
        return []

    if len(recipients) < len(email_payloads):
        email_payloads = email_payloads[: len(recipients)]

    for index, recipient_email in enumerate(recipients):
        if index >= len(email_payloads):
            break
        email_payloads[index]["recipient_email"] = recipient_email

    return email_payloads


def display_stage_summary(stage: int, message: str) -> None:
    """Display a clear stage completion message to the user."""
    separator = "=" * 60
    print(f"\n{separator}")
    print(f"Stage {stage} Complete")
    print(message)
    print(f"{separator}\n")


def print_run_summary(successes: int, failures: int) -> None:
    """Display a polished final summary of the email send run."""
    separator = "=" * 60
    print(f"\n{separator}")
    print("Run complete: the pipeline generated contacts and processed the message sends.")
    print(f"Total messages processed: {successes + failures}")
    print(f"Sent successfully: {successes}")
    print(f"Failures: {failures}")
    print(f"{separator}\n")


def main() -> None:
    """Run the outreach pipeline workflow from a seed company domain."""
    args = parse_arguments()
    seed_domain = args.seed_domain.strip()

    if not seed_domain:
        print("Please provide a valid seed company domain.")
        sys.exit(1)

    logger.info("Starting Automated Outreach Pipeline for %s", seed_domain)
    sample_data_mode = args.sample_data or args.demo or args.demo_contacts or settings.DEMO_MODE
    dry_run_mode = args.dry_run or args.demo_send

    ocean_service = OceanService(api_key=settings.OCEAN_API_KEY, demo_mode=sample_data_mode)
    prospeo_service = ProspeoService(
        api_key=settings.PROSPEO_API_KEY,
        safe_mode=args.safe_mode or settings.PROSPEO_SAFE_MODE,
        demo_mode=sample_data_mode,
    )
    if args.safe_mode or settings.PROSPEO_SAFE_MODE:
        logger.info("Prospeo safe mode enabled: using extra request pacing to reduce rate limit retries.")
    verification_service = EmailVerificationService(
        api_key=settings.PROSPEO_API_KEY,
        base_url=settings.PROSPEO_BASE_URL,
        demo_mode=sample_data_mode,
    )
    brevo_service = BrevoService(api_key=settings.BREVO_API_KEY, demo_mode=dry_run_mode)

    try:
        similar_domains = ocean_service.get_similar_company_domains(seed_domain)
        display_stage_summary(1, f"{len(similar_domains)} companies found")

        if not similar_domains:
            logger.warning("No similar companies found for %s", seed_domain)
            sys.exit(0)

        if args.max_domains and len(similar_domains) > args.max_domains:
            similar_domains = similar_domains[: args.max_domains]
            logger.info(
                "Limiting processing to the first %d similar companies to reduce API usage.",
                args.max_domains,
            )

        raw_contacts = collect_decision_makers(similar_domains, prospeo_service)
        display_stage_summary(2, f"{len(raw_contacts)} decision makers found")

        verified_contacts = verify_contact_emails(raw_contacts, verification_service)
        display_stage_summary(3, f"{len(verified_contacts)} verified emails ready")

        if not verified_contacts:
            logger.warning("No verified contacts found after email verification.")
            sys.exit(0)

        email_payloads = build_email_payloads(verified_contacts)

        if args.recipient_emails:
            email_payloads = apply_recipient_overrides(
                email_payloads, args.recipient_emails
            )

        display_stage_summary(4, f"{len(email_payloads)} outreach messages ready")

        print("Summary:")
        for payload in email_payloads:
            print(
                f"- {payload['recipient_name']} ({payload['recipient_title']}) @ {payload['company_name']} <{payload['recipient_email']}>"
            )
        print()

        if not args.yes and not prompt_user_confirmation():
            logger.info("Email send operation canceled by user.")
            print("Operation canceled.")
            sys.exit(0)

        print("Sending emails...")
        successes = 0
        failures = 0

        for payload in email_payloads:
            result = brevo_service.send_email(
                recipient_email=payload["recipient_email"],
                recipient_name=payload["recipient_name"],
                subject=payload["subject"],
                body=payload["body"],
            )

            if result.get("success"):
                successes += 1
                logger.info("Email sent to %s", payload["recipient_email"])
            else:
                failures += 1
                logger.error(
                    "Failed to send email to %s: %s",
                    payload["recipient_email"],
                    result.get("error"),
                )

        display_stage_summary(
            5,
            f"Email send complete: {successes} success, {failures} failure(s)",
        )
        print_run_summary(successes, failures)

    except Exception as error:
        logger.exception("Pipeline failed: %s", error)
        print("Pipeline failed. See logs for details.")
        sys.exit(1)


if __name__ == "__main__":
    main()
