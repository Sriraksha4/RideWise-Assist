# RideWise Assist

A local conversational assistant for RideWise customers and support agents. It retrieves operational facts from the supplied SQLite database and policy passages from the five supplied PDFs.

## Architecture

```text
Streamlit chat UI
      |
      +--> Session role and customer scope
      |
      +--> SQL assistant --> read-only SQLite --> structured records
      |
      +--> TF-IDF policy retrieval --> PDF text chunks
      |
      +--> NeoStats-hosted OpenAI-compatible chat endpoint
                 |
                 +--> grounded answer with policy source references
```

## Setup (Python 3.10+)

1. Create and activate a virtual environment:

   ```bash
   python -m venv .venv
   # Windows PowerShell
   .venv\Scripts\Activate.ps1
   # macOS/Linux
   source .venv/bin/activate
   ```

2. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Copy `.env.example` to `.env` and fill in ONLY the official event values shared by NeoStats:

   ```env
   OPENAI_API_KEY=...
   OPENAI_BASE_URL=...
   OPENAI_MODEL=...
   ```

   Do not use a personal API key. Never commit `.env` or share event credentials. The sample wrapper alone does not specify a `base_url`; confirm the official endpoint with the organisers.

4. Run:

   ```bash
   streamlit run app.py
   ```

## How to use

- Choose **Customer**, enter a valid `customer_id` from the provided dataset and click **Start new conversation**. This is an evaluation selector, not production authentication.
- Or choose **Support Agent** and click **Start new conversation**.
- Use **Start new conversation** again to reset the chat.

## Data and safety

- The provided database is opened read-only and is not modified.
- For customer sessions, temporary SQLite views restrict customers, bookings, payments, damage reports and associated vehicles to that customer's own records. The original database is untouched.
- Booking-specific refund, late-return, battery, damage, deposit and rental-charge answers use deterministic calculations when the question includes a booking ID (for example, `B-0001`).
- Upcoming-booking answers check both the UPC status and scheduled start; stale UPC records are reported as data inconsistencies.
- SQL is generated as a single SELECT, checked against an allowlist of tables and executed on a read-only connection.
- Policy PDFs are chunked and indexed with local TF-IDF retrieval. This is lexical retrieval, not a semantic embedding model.
- Answers are instructed to use retrieved evidence only and to disclose when information is missing.

## Current limitations

- SQL generation depends on the NeoStats LLM being configured and available.
- TF-IDF retrieval can miss semantically related passages that use different wording.
- The SQL allowlist and read-only connection reduce risk, but generated queries still need thorough testing against adversarial prompts and unseen cases.
- The UI's session role is an evaluation selector, not production authentication.
- The hosted LLM endpoint has not been validated with a live event credential; do not use a personal API key.
