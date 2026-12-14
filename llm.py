"""NeoStats OpenAI-compatible LLM client configuration."""
import os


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

    response = client.chat.completions.create(
        model=os.environ["OPENAI_MODEL"],
        messages=messages,
    )

    return response.choices[0].message.content

