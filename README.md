# Automated Outreach Pipeline

A production-ready Python application built to automate outbound engagement by discovering similar companies, identifying decision makers, and sending personalized outreach emails.

## Project Overview

This project demonstrates a modular outreach pipeline using external APIs. It accepts a seed company domain, finds similar companies, discovers decision makers, resolves verified work emails, generates personalized messages, and sends outreach through a transactional email service.

## Architecture Diagram

```
+----------------+       +----------------+       +----------------+
|  main.py       | ----> | OceanService    | ----> | Ocean.io API    |
|                |       | (similar firms) |       +----------------+
|                |       |                |      
|                |       |                | <----+----------------+
|                |       |                |      | ProspeoService  |
|                |       |                |      | (contacts + email)|
|                |       +----------------+      +----------------+
|                |                       
|                |                       +------> +----------------+
|                |                              | BrevoService     |
+----------------+                              | (email delivery) |
                                                  +----------------+
```

## Setup Instructions

1. Clone the repository:
   ```bash
   git clone <repository-url>
   cd automated-outreach-pipeline
   ```
2. Create a Python 3.11 virtual environment:
   ```bash
   python -m venv .venv
   ```
3. Activate the environment:
   - Windows:
     ```powershell
     .\.venv\Scripts\activate
     ```
   - macOS/Linux:
     ```bash
     source .venv/bin/activate
     ```
4. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
5. Configure environment variables by editing `.env`.

## Environment Variables

The application expects the following variables in `.env`:

```env
OCEAN_API_KEY=your_ocean_api_key_here
PROSPEO_API_KEY=your_prospeo_api_key_here
PROSPEO_API_KEY_HEADER=X-KEY
PROSPEO_API_KEY_PREFIX=
BREVO_API_KEY=xkeysib-your-rest-api-key-here
# If you only have a Brevo SMTP key, use this variable instead:
# BREVO_SMTP_API_KEY=xsmtpsib-your-smtp-api-key-here
BREVO_API_KEY_HEADER=api-key
BREVO_SENDER_EMAIL=sender@example.com
BREVO_SENDER_NAME="Automated Outreach"
PROSPEO_BASE_URL=https://api.prospeo.io
OCEAN_BASE_URL=https://api.ocean.io/v3
OCEAN_SIMILAR_COMPANIES_ENDPOINT=/search/companies
OCEAN_REQUEST_METHOD=POST
OCEAN_API_KEY_HEADER=X-Api-Token
OCEAN_API_KEY_PREFIX=
OCEAN_SEARCH_PAYLOAD={"size":10,"companiesFilters":{"lookalikeDomains":["{seed_domain}"]},"fields":["domain","emails","companySize","industries"]}
PROSPEO_CONTACTS_SEARCH_ENDPOINT=/search-person
BREVO_BASE_URL=https://api.brevo.com/v3
```

Optional Prospeo pacing settings:

```env
PROSPEO_MAX_SEARCH_ATTEMPTS=5
PROSPEO_MAX_ENRICH_ATTEMPTS=3
PROSPEO_RATE_LIMIT_RETRY_BASE_SECONDS=5
PROSPEO_SEARCH_DELAY_SECONDS=5.0
PROSPEO_ENRICH_DELAY_SECONDS=2.0
PROSPEO_SAFE_MODE=false
```

If your API provider uses a different base URL, auth header, or payload, update the corresponding env values above.

For fully automated execution without a confirmation prompt, run with `--yes`.

You can also limit how many similar companies the pipeline processes by using `--max-domains`. This is useful when your Prospeo account has a low API quota or strict rate limits.

To use sample data but send actual emails to specific recipients, use:

```bash
python main.py openai.com --sample-data --recipient-emails rohanjhadhv@gmail.com,rohanjadhav2327@gmail.com --yes
```

To simulate email sending instead of delivering through Brevo, add `--dry-run`.

For a demo that does not require real API responses, use sample data:

```bash
python main.py openai.com --sample-data
```

Or set `DEMO_MODE=true` in `.env` to enable sample data automatically.

## Running the Project

Use the seed company domain as the only argument:

```bash
python main.py openai.com
```

The pipeline will display progress by stage:

- Stage 1: Similar companies discovered
- Stage 2: Decision makers found
- Stage 3: Verified emails prepared
- Stage 4: Confirmation prompt and send status

## API Integrations

- `OceanService` uses the Ocean.io API to identify similar companies by domain.
- `ProspeoService` discovers decision makers and resolves verified work emails.
- `BrevoService` sends outreach messages through the Brevo transactional email API.

## Screenshots

> Add screenshots for the following stages if available:
>
> 1. Terminal output after running `main.py`
> 2. `logs/app.log` contents
> 3. `.env` configuration example
>
> Example:
>
> ![Pipeline stages](screenshots/pipeline-stages.png)
> ![Log file output](screenshots/log-output.png)

## Demo

1. Start the application:
   ```bash
   python main.py openai.com
   ```
2. Confirm the summary output.
3. Approve sending emails by entering `Y`.
4. Review success/failure results and logs in `logs/app.log`.

## Future Improvements

- Add unit tests for each service and the email generator
- Introduce async HTTP calls for faster batch processing
- Add rate limit backoff with dynamic delay handling
- Support templated outreach sequences and A/B variants
- Store outreach history in a database for analytics
- Add environment-specific configuration for staging/production

## Project Structure

- `main.py` - CLI orchestration and workflow management
- `config.py` - environment loading and validation
- `services/` - Ocean, Prospeo, and Brevo API clients
- `models/` - domain model definitions
- `utils/` - logger configuration, validation, and email generation
- `logs/` - runtime application logs
