# Design decisions

## Three important decisions

1. **Separate structured and unstructured retrieval.** Booking, payment, customer, vehicle and damage facts belong in SQLite; policy terms belong in the supplied PDFs. SQL is used for operational facts and retrieval is used for policy passages. This avoids trying to store changing transaction data in a vector index.
2. **Enforce customer scope below the language model.** Customer sessions use temporary views that expose only the signed-in customer's records and related vehicles. The database is opened read-only. This is safer than relying only on a prompt telling the model not to reveal other customers' data.
3. **Use source-grounded answers and expose evidence.** Retrieved policy passages include source filename and page. The assistant is instructed to state when evidence is missing rather than inventing an answer.

## Alternatives considered and rejected

- **One vector index for all content:** rejected because exact booking/payment values and aggregates are better queried from SQL.
- **Let the LLM access the database without restrictions:** rejected because it creates unnecessary data exposure and write-operation risks.
- **A fully polished frontend before retrieval works:** rejected in favour of a small Streamlit interface and time spent on correctness and access control.

## Current failure modes / limitations

- SQL generation requires the event LLM endpoint and may fail when the service is unavailable or rate-limited.
- TF-IDF is lexical and may retrieve weak passages for paraphrased questions.
- Booking-specific refund, rental, late-return, battery, deposit and damage calculations are deterministic when a booking ID is supplied; broader natural-language scenarios still depend on retrieval and the LLM.
- The hosted event endpoint has not been validated with a live event credential.
- The role selector is for the hackathon evaluator, not a real identity/authentication system.
- Generated SQL validation is a safety layer, not a substitute for a full query planner and adversarial security testing.

## What I would build with one more week

- Replace lexical retrieval with the event-approved embedding model (if supplied) and add reranking and retrieval evaluation.
- Add structured tool schemas instead of free-form SQL generation, plus query timeouts, audit logs and rate-limit handling.
- Expand adversarial testing for customer isolation, SQL safety, policy effective dates, UTC/IST boundaries, and unseen multi-turn conversations.
- Integrate real authentication and role-based permissions for production deployment.
