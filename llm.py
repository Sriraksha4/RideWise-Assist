"""NeoStats OpenAI-compatible LLM client configuration."""
import os


class LLMRequestError(RuntimeError):
    """A request to the configured NeoStats model failed."""


def config_status():
    # The supplied wrapper includes an API key and model but no base_url.
    # OpenAI's default endpoint is used when NeoStats does not specify one.
    missing = [name for name in ("OPENAI_API_KEY", "OPENAI_MODEL") if not os.getenv(name)]
    return missing


def get_client():
    missing = config_status()
    if missing:
        raise RuntimeError(
            "Missing LLM configuration: " + ", ".join(missing)
            + ". Add the official event values to your local .env file."
        )
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise RuntimeError("OpenAI Python SDK is missing. Run: pip install -r requirements.txt") from exc

    kwargs = {"api_key": os.environ["OPENAI_API_KEY"]}
    base_url = os.getenv("OPENAI_BASE_URL", "").strip()
    if base_url:
        kwargs["base_url"] = base_url
    return OpenAI(**kwargs)

def complete(messages):
    client = get_client()
    from openai import APIError

    try:
        response = client.chat.completions.create(
            model=os.environ["OPENAI_MODEL"],
            messages=messages,
        )
    except APIError as exc:
        raise LLMRequestError(
            "The NeoStats request failed. Retry later or check the event service."
        ) from exc

    if not response.choices:
        raise LLMRequestError("The NeoStats model returned no response.")

    content = response.choices[0].message.content
    if not content or not content.strip():
        raise LLMRequestError("The NeoStats model returned an empty response.")

    return content.strip()

