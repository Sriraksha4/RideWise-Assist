# 🛵 RideWise Assist
### AI-Powered Customer & Support Assistant

RideWise Assist is a role-aware conversational assistant built for a two-wheeler and electric vehicle rental platform. It answers customer and support-agent questions using structured operational data stored in SQLite and policy information extracted from the supplied PDF documents.

The application combines **Text-to-SQL, Retrieval-Augmented Generation (RAG), deterministic business-rule calculations, and a configurable OpenAI-compatible chat-completions endpoint** to generate evidence-grounded responses.

---

## 1. Problem Statement

Rental-platform information is distributed across multiple sources:

- Customer, vehicle, booking and payment records are stored in a relational database.
- Rental terms, cancellation rules, refund conditions and penalty schedules are documented in PDF files.
- Customers and support agents need different levels of information access.
- Incorrect answers about refunds, penalties and booking status can lead to customer dissatisfaction and operational errors.

RideWise Assist provides one conversational interface to access these sources while applying role-based data restrictions and business rules.

## 2. Key Features

### Conversational interface
- Streamlit-based chat application.
- Separate Customer and Support Agent sessions.
- Conversation history within the active session.
- New conversation and clear conversation controls.

### Structured database question answering
- Generates SQLite SELECT queries from natural-language questions.
- Retrieves booking, payment, customer, vehicle and damage-report information.
- Supports operational questions and aggregate queries.
- Limits query results to 50 rows.

### Policy-based RAG
- Extracts text from the supplied policy PDFs using PyPDF.
- Splits policy text into overlapping chunks.
- Uses TF-IDF vectorization and cosine similarity for retrieval.
- Returns relevant policy passages with document names and page numbers.
- Supports source filtering for cancellation-policy versions.

### Deterministic business calculations
Booking-specific calculations are implemented in Python rather than delegated entirely to the LLM.

Supported calculations include:
- Cancellation refund percentages.
- Rental charges.
- Late-return fees.
- EV low-battery fees.
- Security deposits.
- Damage charges.

### Data-quality awareness
- Detects upcoming bookings whose scheduled start is already in the past.
- The supplied data contains bookings marked `UPC` whose scheduled start is in the past. These are excluded from current-upcoming results and reported as stale records.
- Distinguishes successful, failed and pending payments.
- Reports when required booking or payment information is missing.
- Avoids calculating certain charges when the necessary evidence is unavailable.

### Transparency
- Displays retrieved policy sources.
- Uses generated SQL results to ground answers and can display the generated query for transparency.
- Uses source references in deterministic policy calculations.
- Communicates missing information instead of inventing values.

---

## 3. Technology Stack

| Component | Technology |
|---|---|
| Frontend | Streamlit |
| Programming language | Python 3.10+ (validated with Python 3.12) |
| Database | SQLite |
| LLM integration | OpenAI Python SDK, Chat Completions API |
| LLM endpoint | Configurable OpenAI-compatible endpoint |
| PDF extraction | `pypdf` (`PdfReader`) |
| Text vectorization | Scikit-learn TF-IDF |
| Similarity calculation | Cosine similarity |
| Configuration | python-dotenv |
| Testing | Python `unittest`, Streamlit `AppTest` |
| Version control | Git and GitHub |

**Important:** The policy retrieval implementation uses TF-IDF lexical retrieval. It does not use transformer-based embeddings, a vector database, or LangChain.
`pandas` is present in `requirements.txt`, but the current application modules do not import it.

---

## 4. System Architecture

```text
                  USER
                    |
                    v
             STREAMLIT CHAT UI
                    |
                    v
             SESSION MANAGEMENT
                    |
          +---------+---------+
          |                   |
          v                   v
       CUSTOMER          SUPPORT AGENT
          |                   |
          +---------+---------+
                    |
                    v
             QUESTION ROUTING
                    |
       +------------+-------------+
       |            |              |
       v            v              v
  BUSINESS RULES  SQL AGENT     POLICY RAG
       |            |              |
       v            v              v
  Python Logic  Configured LLM  PDF Documents
                    |              |
                    v              v
               SQL VALIDATION   TF-IDF SEARCH
                    |              |
                    v              |
              READ-ONLY DB         |
                    |              |
                    +-------+------+
                            |
                            v
                    CONTEXT ASSEMBLY
                            |
                            v
                    CONFIGURED LLM ENDPOINT
                            |
                            v
                   GROUNDED RESPONSE
```

The application separates structured operational data from unstructured policy information.

- SQL is used for database facts.
- RAG is used for policy passages.
- Python business rules are used for deterministic calculations.
- The LLM is used for SQL generation and natural-language response generation.

---

## 5. Project Structure

```text
RideWise-Assist/
│
├── app.py
├── db.py
├── llm.py
├── sql_agent.py
├── policy_rag.py
├── business_rules.py
│
├── data/
│   ├── ridewise.db
│   │
│   └── policies/
│       ├── 01_Rental_Agreement_and_Terms.pdf
│       ├── 02_Cancellation_and_Refund_Policy_v1.pdf
│       ├── 03_Cancellation_and_Refund_Policy_v2.pdf
│       ├── 04_Late_Return_and_Damage_Penalty_Schedule.pdf
│       └── 05_EV_User_Guide_and_FAQ.pdf
│
├── test_smoke.py
├── test_business_rules.py
├── test_policy_rag.py
├── test_sql_agent.py
│
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
└── DECISIONS.md
```

### Module responsibilities

| File | Responsibility |
|---|---|
| `app.py` | Streamlit UI, session handling, question routing and response generation |
| `db.py` | Read-only SQLite connection, customer scoping and database helper functions |
| `llm.py` | OpenAI-compatible LLM configuration and API communication |
| `sql_agent.py` | SQL generation, query validation, authorization and execution |
| `policy_rag.py` | PDF extraction, chunking, TF-IDF indexing and policy retrieval |
| `business_rules.py` | Deterministic rental, refund and penalty calculations |
| `test_smoke.py` | Database, SQL-validation and policy-index smoke checks |
| `test_business_rules.py` | Business calculation tests |
| `test_policy_rag.py` | Policy retrieval tests |
| `test_sql_agent.py` | SQL validation and access-control tests |

---

## 6. Database Design

The application uses the supplied SQLite database. The original database is opened in read-only mode.

The five operational tables are:

### Customers
Stores customer information, including customer ID, name, city, KYC status and customer tier.

### Vehicles
Stores vehicle information, including vehicle ID, registration number, vehicle type, model, hub, hourly rate, daily rate and availability status.

### Bookings
Stores booking information, including customer ID, vehicle ID, booking timestamps, scheduled rental period, actual return time and booking status.

### Payments
Stores booking payments, deposits, penalties and refunds, including amounts, GST, payment method and payment status.

### Damage Reports
Stores vehicle damage information, including category, severity, assessed cost and claim status.

### Important database conventions

- Monetary values are in Indian Rupees.
- Timestamps are stored in UTC.
- Booking statuses:
  - `UPC` – Upcoming
  - `ONG` – Ongoing
  - `CMP` – Completed
  - `CNL_U` – Cancelled by customer
  - `CNL_S` – Cancelled by RideWise
  - `NSH` – No-show
- Payment statuses include `SUCCESS`, `FAILED` and `PENDING`.
- Refund amounts are stored as negative values.

---

## 7. Role-Based Access Control

RideWise Assist provides two evaluation roles.

### Customer

A customer enters a customer ID to start a session.

Customer access is restricted to:
- Their own customer record.
- Their own bookings.
- Payments associated with their bookings.
- Damage reports associated with their bookings.
- Vehicles associated with their bookings.

The application creates temporary SQLite views to restrict customer records.

The original database is not modified.

Additional restrictions:
- Customer queries cannot access other customers' records.
- Sensitive customer fields are restricted at the SQLite authorization layer.
- Booking-specific calculations check customer ownership before retrieving booking data.

### Support Agent

Support-agent sessions can access operational records needed for support queries, subject to the SQL table and column restrictions.

**Security limitation:** The role selector is intended for hackathon evaluation. It is not real employee authentication. Production deployment requires authenticated identities and server-side authorization.

---

## 8. SQL Agent Implementation

The SQL assistant converts natural-language questions into SQLite queries.

### Workflow

1. Receive the user's question.
2. Retrieve the available database schema.
3. Include the user's role and database constraints in the SQL-generation prompt.
4. Ask the configured OpenAI-compatible LLM to generate one SELECT query.
5. Validate the generated SQL.
6. Apply SQLite authorization rules.
7. Execute the query against the read-only database connection.
8. Return the result for response generation.

### Query validation

The SQL validation layer checks for:
- SELECT or WITH query structure.
- Multiple SQL statements.
- SQL comments.
- Database-qualified table references.
- Tables outside the allowed table list.

SQLite's authorizer additionally restricts database reads and sensitive columns.

The application also rejects query results exceeding 50 rows.

These controls reduce risk, but generated SQL still requires adversarial testing and security improvements before production use.

---

## 9. Retrieval-Augmented Generation (RAG)

The RAG module retrieves policy information from the supplied PDF documents.

### Document ingestion

The application uses PyPDF to extract text from the five customer policy documents.

The hackathon use-case instruction PDF is not indexed as a customer policy.

### Chunking strategy

The extracted text is normalized by removing repeated whitespace.

A custom sliding-window chunking approach is used:

| Parameter | Value |
|---|---:|
| Chunk size | 850 characters |
| Chunk overlap | 140 characters |
| Step size | Approximately 710 characters |

Overlapping chunks help retain some context between adjacent text segments.

### Vectorization

The application uses:

`TfidfVectorizer`

Configuration:
- English stop words.
- Unigrams and bigrams.
- Maximum of 30,000 features.

Each policy chunk is converted into a TF-IDF feature vector.

### Retrieval

When a user asks a policy question:

1. The question is transformed using the same fitted TF-IDF vectorizer.
2. Cosine similarity is calculated against policy chunk vectors.
3. Results are sorted by similarity.
4. The top five results are considered.
5. Results below the minimum relevance score of 0.15 are discarded.
6. The retrieved passages are supplied as policy context.

The source filename and PDF page number are retained for traceability.

### Scanned annexures

Two scanned policy annexures are represented through manually transcribed text in `policy_rag.py`:

- Cancellation and refund policy v2 annexure.
- Late-return grace-period annexure.

Their original document filenames and page references are retained.

### Policy version handling

Cancellation questions can filter retrieval to the relevant policy documents.

For booking-specific questions, the application uses the booking's `booked_at` timestamp to determine whether policy v1 or v2 applies.

This prevents the system from blindly treating all cancellation rules as one policy.

### RAG limitations

- TF-IDF is lexical retrieval, not semantic embedding retrieval.
- Paraphrased questions may retrieve weaker results.
- Fixed character-based chunks can split sentences or clauses.
- The manually transcribed annexures should be checked against their original scanned pages.

---

## 10. Deterministic Business Rules

The `business_rules.py` module implements important financial calculations using Python's `Decimal` type.

This reduces dependence on LLM-generated numerical answers.

### Cancellation and refund calculations

- Policy version is selected using the booking timestamp.
- Refund percentage is determined using cancellation time and scheduled pickup time.
- RideWise cancellations and no-shows are handled separately.
- Rental and GST refunds are calculated proportionally.
- Successful recorded refunds are considered separately from the calculated refund.

### Rental charge calculation

- Rental duration must be a whole number of hours.
- Minimum duration is two hours.
- Full 24-hour periods use the daily rate.
- Remaining hours use the hourly rate, capped at the daily rate.

### Late-return calculation

- Late duration is rounded up to the next billable hour.
- The late-return rate is 1.5 times the hourly rate.
- GOLD customers receive the configured 30-minute grace period.
- If the GOLD grace period is exceeded, the full lateness is calculated.

### EV battery fee

- A return battery level below 10% triggers the configured base fee of ₹150.
- A return battery level of 10% or above does not trigger that fee.
- GST is calculated separately.

### Security deposit

The expected deposit depends on vehicle type and rental duration.

### Damage charge

Only damage claims with `CHARGED` status are included in the chargeable total. OPEN, DISPUTED and WAIVED claims are not treated as currently chargeable.

The calculations are based on available database fields and supplied policy rules. Missing or inconsistent records are reported rather than silently assumed.

---

## 11. Installation and Setup

### Prerequisites

- Python 3.10 or newer.
- Git.
- Access to the official event LLM credentials and endpoint.
- The supplied RideWise database and policy documents.

### Clone the repository

```bash
git clone https://github.com/Sriraksha4/RideWise-Assist.git
cd RideWise-Assist
```

### Create a virtual environment

Windows:

```bash
python -m venv .venv
.venv\Scripts\activate
```

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### Install dependencies

```bash
pip install -r requirements.txt
```

### Configure environment variables

Create a local `.env` file from `.env.example` only if you do not already have a `.env`; do not overwrite existing credentials.

Windows PowerShell:
```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

macOS/Linux:
```bash
if [ ! -f .env ]; then cp .env.example .env; fi
```

Set the required official event values:

```env
OPENAI_API_KEY=your_official_event_api_key
OPENAI_MODEL=your_official_model_name
```

`OPENAI_BASE_URL` is optional in the code. Set it only to the endpoint supplied by the event organizers. If it is unset, the OpenAI SDK uses its default endpoint; it does not automatically connect to NeoStats.

Use only authorized event credentials. Never paste API keys into chat or commit `.env` to GitHub. If a key has been exposed, revoke it and replace it.

The model and endpoint are not verified until a real request succeeds. Confirm both with the event organizers before sending requests.

---

## 12. Running the Application

Start the Streamlit application:

```bash
streamlit run app.py
```

Streamlit will display a local URL, normally:

```text
http://localhost:8501
```

Open the URL in your browser.

### Starting a Customer session

1. Select Customer.
2. Enter a valid customer ID from the supplied database.
3. Click Start new conversation.
4. Ask questions about your own bookings, payments and policies.

### Starting a Support Agent session

1. Select Support Agent.
2. Click Start new conversation.
3. Ask operational questions about bookings, customers, vehicles, payments and policies.

---

## 13. Example Questions

### Customer questions

- What is my registered city?
- Show my bookings.
- What is the status of my booking?
- What happens if I cancel my booking?
- How much is my late-return charge?
- What is the EV battery penalty?
- What is the security deposit?

### Support Agent questions

- How many customers are registered in Bengaluru?
- Show upcoming bookings.
- Which vehicles are under maintenance?
- Show failed payments.
- Find bookings with inconsistent upcoming status.
- Explain the cancellation policy.
- What is the late-return penalty for GOLD customers?

Actual answers depend on the supplied database records, policy documents and available LLM configuration.

---

## 14. Testing

The project includes tests for database access, business calculations, SQL validation and policy retrieval.

Run the offline unit tests:

```bash
python -m unittest -v test_business_rules test_sql_agent test_policy_rag
python test_smoke.py
```

The Streamlit UI and direct-answer paths can also be exercised with Streamlit `AppTest`. No live LLM integration tests are included, so the external service is not contacted by these commands.

### Test coverage areas

- Customer record scoping.
- Customer booking ownership.
- Restricted customer and payment fields.
- SQL statement validation.
- Query result limits.
- Cancellation policy version boundaries.
- Refund calculations.
- Rental charge calculations.
- Late-return grace periods.
- EV battery fee boundaries.
- Security deposit calculations.
- Damage claim status handling.
- Policy document retrieval.
- Scanned annexure retrieval.

Tests that require external LLM credentials should be distinguished from offline unit tests.

---

## 15. Security and Reliability Considerations

The project includes several safeguards:

1. Read-only SQLite connections.
2. Temporary customer-scoped database views.
3. SQL query validation.
4. SQLite authorizer restrictions.
5. Restricted sensitive columns.
6. Query result limits.
7. Deterministic financial calculations.
8. Policy source and page references.
9. Environment-variable-based credential configuration.
10. Missing-evidence handling.

These are application-level safeguards for the hackathon prototype, not a production security certification.

---

## 16. Current Limitations and Future Improvements

### Current limitations

- The SQL agent and natural-language policy answers depend on the configured LLM endpoint.
- TF-IDF retrieval may miss semantically similar questions.
- Character-based chunking can split policy clauses.
- The customer ID selector does not authenticate the actual customer.
- The support-agent selector does not authenticate employees.
- The configured LLM endpoint and model have not been validated with live event credentials.
- Generated SQL and business-rule behavior need continued adversarial and hidden-case testing.

### Future improvements

- Use an event-approved embedding model and semantic retrieval.
- Add reranking and retrieval evaluation.
- Introduce real authentication and production-grade role-based access control.
- Add audit logging and query timeouts.
- Improve policy-version selection and document metadata filtering.
- Expand automated tests for adversarial prompts and data inconsistencies.
- Add operational anomaly detection and monitoring.
- Improve multilingual question handling.

---

## 17. Design Decisions

The main architectural decisions and rejected alternatives are documented separately in [`DECISIONS.md`](DECISIONS.md).

The core design principles are:

- Use SQL for structured operational facts.
- Use RAG for unstructured policy documents.
- Enforce customer restrictions below the LLM layer.
- Use deterministic code for financial calculations.
- Keep the supplied database and policy documents unchanged.
- Prefer evidence-grounded answers over unsupported responses.

---

## 18. Author

**Project:** RideWise Assist  
**Repository:** [GitHub – RideWise Assist](https://github.com/Sriraksha4/RideWise-Assist)

Developed as part of the NeoStats AI Engineer Intern Hackathon.

