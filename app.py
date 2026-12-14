import json
import re
import streamlit as st

from dotenv import load_dotenv
from db import customer_city, customer_count_by_city, customer_exists
from policy_rag import PolicyRetriever
from llm import complete, config_status
from sql_agent import run_question


# --------------------------------------------------
# 1. APPLICATION CONFIGURATION
# --------------------------------------------------

load_dotenv()

st.set_page_config(
    page_title="RideWise Assist",
    page_icon="🛵",
    layout="wide"
)

st.title("🛵 RideWise Assist")

st.caption(
    "Customer and support assistant · "
    "Answers grounded in the supplied RideWise database "
    "and policy documents"
)


# --------------------------------------------------
# 2. INITIALIZE SESSION STATE
# --------------------------------------------------

if "messages" not in st.session_state:
    st.session_state.messages = []

if "session_role" not in st.session_state:
    st.session_state.session_role = None

if "session_customer" not in st.session_state:
    st.session_state.session_customer = None


# --------------------------------------------------
# 3. LOAD POLICY RETRIEVER
# --------------------------------------------------

@st.cache_resource(show_spinner="Indexing RideWise policy documents...")
def get_retriever():
    return PolicyRetriever()


try:
    retriever = get_retriever()
except Exception as exc:
    st.error(f"Policy document loading failed: {exc}")
    st.stop()


# --------------------------------------------------
# 4. SIDEBAR - USER AUTHENTICATION
# --------------------------------------------------

with st.sidebar:

    st.header("Start a session")

    role = st.radio(
        "I am a",
        ["Customer", "Support Agent"]
    )

    customer_id = None
    valid = False

    # Customer authentication
    if role == "Customer":

        customer_id = st.text_input(
            "Customer ID",
            placeholder="e.g. CUST0001"
        ).strip().upper()

        if customer_id:

            try:
                valid = customer_exists(customer_id)

                if valid:
                    st.success("Customer verified")
                else:
                    st.error("Customer ID not found")

            except Exception as exc:
                st.error(f"Database validation failed: {exc}")

    # Support agent session
    else:

        valid = True

        st.info("Support-agent evaluation session")

    # Start conversation
    if st.button(
        "Start new conversation",
        use_container_width=True
    ):

        if role == "Customer" and not valid:

            st.error("Please enter a valid customer ID.")

        else:

            st.session_state.messages = []
            st.session_state.session_role = role
            st.session_state.session_customer = customer_id

            st.rerun()

    # Clear conversation
    if st.button(
        "Clear conversation",
        use_container_width=True
    ):

        st.session_state.messages = []

        st.rerun()

    st.divider()

    # LLM configuration status
    missing = config_status()

    if missing:

        st.warning(
            "LLM not configured yet. "
            "Add the official NeoStats credentials to .env. "
            "Do not use a personal key."
        )

    else:

        st.success("LLM configuration detected")


# --------------------------------------------------
# 5. VERIFY ACTIVE SESSION
# --------------------------------------------------

active = (
    st.session_state.session_role == role
    and (
        role != "Customer"
        or st.session_state.session_customer == customer_id
    )
)

if not active:

    st.info(
        "Choose your role in the sidebar. "
        "Customers must enter a valid customer ID, "
        "then click Start new conversation."
    )

    st.stop()


# Recheck customer existence before allowing access
if role == "Customer":

    if not customer_exists(customer_id):

        st.error("Customer verification failed. Start a new session.")

        st.session_state.session_role = None
        st.session_state.session_customer = None

        st.stop()


# --------------------------------------------------
# 6. DISPLAY CONVERSATION HISTORY
# --------------------------------------------------

for msg in st.session_state.messages:

    with st.chat_message(msg["role"]):

        st.markdown(msg["content"])

        # Display retrieved policy sources
        if msg.get("sources"):

            with st.expander("Retrieved policy sources"):

                for src in msg["sources"]:

                    st.caption(
                        f"{src['source']} · "
                        f"Page {src['page']} · "
                        f"Relevance {src['score']:.2f}"
                    )


# --------------------------------------------------
# 7. CHAT INPUT
# --------------------------------------------------

question = st.chat_input(
    "Ask about bookings, payments, refunds, penalties, vehicles or policies..."
)


# --------------------------------------------------
# 8. PROCESS USER QUESTION
# --------------------------------------------------

if question:

    # Store user question
    st.session_state.messages.append({
        "role": "user",
        "content": question
    })

    with st.chat_message("user"):

        st.markdown(question)

    with st.chat_message("assistant"):

        with st.spinner(
            "Checking RideWise records and policies..."
        ):

            try:

                # ----------------------------------
                # A. RETRIEVE POLICY INFORMATION
                # ----------------------------------

                policy_hits = retriever.search(
                    question,
                    k=5
                )

                policy_context = "\n\n".join(
                    [
                        (
                            f"SOURCE: {h['source']} "
                            f"| PAGE: {h['page']}\n"
                            f"{h['text']}"
                        )
                        for h in policy_hits
                    ]
                )


                # ----------------------------------
                # B. DETERMINE WHETHER SQL IS NEEDED
                # ----------------------------------

                lower = question.lower()
                normalized_question = lower.strip().rstrip("?!., ")
                city_request = (
                    role == "Customer"
                    and "city" in lower
                    and (
                        normalized_question in {"city", "my city"}
                        or any(
                            term in lower
                            for term in (
                                "customer",
                                "cutomer",
                                "my account",
                                "my profile",
                                "registered city",
                            )
                        )
                    )
                    and not any(
                        term in lower
                        for term in ("hub", "booking", "vehicle", "trip", "policy")
                    )
                )
                direct_answer = None
                if city_request:
                    city = customer_city(customer_id)
                    direct_answer = (
                        f"Your registered city is {city}."
                        if city
                        else "Your RideWise customer record does not list a city."
                    )

                city_match = re.search(
                    r"\b(?:in|from)\s+([A-Za-z][A-Za-z '-]*)\s*[?!.]*\s*$",
                    question,
                    flags=re.IGNORECASE,
                )
                city_count_request = (
                    bool(re.search(r"\b(?:how many|count|number of)\b", lower))
                    and bool(re.search(r"\b(?:users?|customers?)\b", lower))
                    and city_match is not None
                )

                if city_count_request:
                    if role == "Customer":
                        direct_answer = (
                            "I can provide your own account information, "
                            "but not aggregate counts across RideWise customers."
                        )
                    else:
                        city_count = customer_count_by_city(
                            city_match.group(1).strip()
                        )
                        if city_count is None:
                            direct_answer = (
                                f"I couldn't match '{city_match.group(1).strip()}' "
                                "to a city in the customer records. Please check "
                                "the spelling."
                            )
                        else:
                            city_name, count = city_count
                            direct_answer = (
                                f"RideWise records show {count} customers "
                                f"in {city_name}."
                            )

                name_request = lower.strip().rstrip("?!., ") in {
                    "name",
                    "my name",
                    "what is my name",
                    "what's my name",
                    "my full name",
                    "what is my full name",
                    "what's my full name",
                }

                operational_terms = [
                    "booking",
                    "payment",
                    "paid",
                    "refund",
                    "customer",
                    "vehicle",
                    "maintenance",
                    "damage",
                    "penalty",
                    "kyc",
                    "hub",
                    "battery",
                    "return",
                    "status",
                    "transaction",
                    "count",
                    "how many",
                    "show me"
                ]

                needs_sql = not (city_request or city_count_request) and (
                    any(
                        term in lower
                        for term in operational_terms
                    ) or (role == "Customer" and name_request)
                )

                sql_context = ""
                sql_used = None

                if needs_sql:
                    sql_question = question
                    if role == "Customer" and name_request:
                        sql_question = (
                            "What is the full_name of the signed-in customer?"
                        )

                    sql_used, columns, rows = run_question(
                        sql_question,
                        role,
                        customer_id
                    )

                    sql_context = (
                        "\nSQL used (for transparency):\n"
                        + str(sql_used)
                        + "\nDatabase results:\n"
                        + json.dumps(
                            rows,
                            default=str,
                            ensure_ascii=False
                        )
                    )


                # ----------------------------------
                # C. CHECK AVAILABLE CONTEXT
                # ----------------------------------

                if direct_answer is not None:

                    answer = direct_answer

                elif name_request and role == "Support Agent":

                    answer = (
                        "Please provide the customer ID whose name you need. "
                        "I can't return customer names from an unspecified request."
                    )

                elif not sql_context and not policy_context:

                    answer = (
                        "I couldn't find relevant information "
                        "in the supplied RideWise records or policies. "
                        "Please rephrase your question or contact support."
                    )

                else:

                    # ----------------------------------
                    # D. SYSTEM PROMPT
                    # ----------------------------------

                    system = f"""
You are RideWise Assist, a careful customer-support assistant.

CURRENT USER ROLE: {role}
CUSTOMER ID: {customer_id or 'Not applicable'}

YOUR RESPONSIBILITIES:

1. Answer using ONLY the supplied database results
   and retrieved policy documents.

2. Never invent customer information, booking details,
   payments, refunds or policy rules.

3. If information is insufficient, clearly explain
   what is missing.

4. CUSTOMERS may only receive their own personal
   records and publicly available policy information.

5. SUPPORT AGENTS may receive operational records
   for legitimate support queries.

6. Never reveal another customer's personal data.

7. Explain calculations and show all monetary values
   in Indian Rupees (INR).

8. When calculating refunds, distinguish booking date
   from cancellation date.

9. Cite policy claims using:
   [filename, page N]

10. If database records support an answer, mention
    that the information is based on RideWise records.

11. If policy documents conflict or are ambiguous,
    explain the ambiguity instead of guessing.

12. Never claim that an action such as a refund,
    cancellation or payment has been completed unless
    the supplied data confirms it.

13. Do not expose unnecessary SQL implementation details.

Answer in simple, clear and professional language.
"""

                    # ----------------------------------
                    # E. CALL LLM
                    # ----------------------------------

                    answer = complete([
                        {
                            "role": "system",
                            "content": system
                        },
                        {
                            "role": "user",
                            "content": (
                                f"Question: {question}\n\n"

                                f"DATABASE CONTEXT:\n"
                                f"{sql_context or 'Not queried for this question.'}\n\n"

                                f"POLICY CONTEXT:\n"
                                f"{policy_context or 'No relevant policy passage retrieved.'}"
                            )
                        }
                    ])


                # ----------------------------------
                # F. DISPLAY ANSWER
                # ----------------------------------

                st.markdown(answer)


                # ----------------------------------
                # G. DISPLAY POLICY SOURCES
                # ----------------------------------

                if policy_hits:

                    with st.expander(
                        "Retrieved policy sources"
                    ):

                        for h in policy_hits:

                            st.caption(
                                f"{h['source']} · "
                                f"Page {h['page']} · "
                                f"Relevance {h['score']:.2f}"
                            )


                # ----------------------------------
                # H. DISPLAY SQL QUERY
                # ----------------------------------

                if sql_used:

                    with st.expander(
                        "Database query used"
                    ):

                        st.code(
                            sql_used,
                            language="sql"
                        )


                # ----------------------------------
                # I. SAVE ASSISTANT RESPONSE
                # ----------------------------------

                st.session_state.messages.append({
                    "role": "assistant",
                    "content": answer,
                    "sources": policy_hits
                })


            # --------------------------------------
            # J. ERROR HANDLING
            # --------------------------------------

            except Exception as exc:

                answer = (
                    "I couldn't complete that request safely. "
                    f"Error details: {exc}"
                )

                st.error(answer)

                st.session_state.messages.append({
                    "role": "assistant",
                    "content": answer
                })
