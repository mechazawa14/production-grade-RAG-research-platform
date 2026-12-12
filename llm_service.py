import os
import logging

import httpx

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, ValidationError


load_dotenv()

logger = logging.getLogger(__name__)

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

GEMINI_MODEL = os.getenv(
    "GEMINI_MODEL", "gemini-3.6-flash"
)

GROQ_MODEL = os.getenv(
    "GROQ_MODEL", "openai/gpt-oss-120b"
)

PRIMARY_PROVIDER = os.getenv(
    "LLM_PRIMARY_PROVIDER", "gemini"
).lower()


class LLMGenerationError(RuntimeError):
    pass


# ---------- Gemini Provider ----------

def generate_with_gemini(
    prompt: str,
    response_schema: type[BaseModel] | None = None
) -> str:

    if not GEMINI_API_KEY:
        raise LLMGenerationError(
            "Gemini API key is missing"
        )

    with genai.Client(
        api_key=GEMINI_API_KEY,
        http_options=types.HttpOptions(
            timeout=30000
        )
    ) as client:

        config = None

        if response_schema is not None:
            config = types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=response_schema
            )

        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=config
        )

        return response.text


# ---------- Groq Provider ----------

def generate_with_groq(
    prompt: str,
    response_schema: type[BaseModel] | None = None
) -> str:

    if not GROQ_API_KEY:
        raise LLMGenerationError(
            "Groq API key is missing"
        )

    payload = {
        "model": GROQ_MODEL,
        "messages": [
            {
                "role": "user",
                "content": prompt
            }
        ]
    }

    if response_schema is not None:

        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": {
                "name": response_schema.__name__,
                "strict": False,
                "schema": response_schema.model_json_schema()
            }
        }

    response = httpx.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {GROQ_API_KEY}",
            "Content-Type": "application/json"
        },
        json=payload,
        timeout=30.0
    )

    response.raise_for_status()

    result = response.json()

    return result["choices"][0]["message"]["content"]


# ---------- Unified LLM Interface ----------

def generate_text(
    prompt: str,
    response_schema: type[BaseModel] | None = None
) -> str:

    providers = {
        "gemini": generate_with_gemini,
        "groq": generate_with_groq
    }

    if PRIMARY_PROVIDER not in providers:
        raise LLMGenerationError(
            "Invalid primary LLM provider"
        )

    provider_order = [
        PRIMARY_PROVIDER,
        "groq" if PRIMARY_PROVIDER == "gemini"
        else "gemini"
    ]

    for provider in provider_order:

        try:

            logger.info(
                "Attempting LLM generation with %s",
                provider
            )

            result = providers[provider](
                prompt,
                response_schema
            )

            if not result or not result.strip():
                raise LLMGenerationError(
                    "Empty LLM response"
                )

            if response_schema is not None:
                response_schema.model_validate_json(result)

            logger.info(
                "LLM generation successful with %s",
                provider
            )

            return result

        except Exception as exc:

            logger.warning(
                "LLM provider %s failed: %s (status=%s)",
                provider,
                type(exc).__name__,
                getattr(exc, "code", None)
                or getattr(
                    getattr(exc, "response", None),
                    "status_code",
                    None
                )
            )

    raise LLMGenerationError(
        "All configured LLM providers failed"
    )