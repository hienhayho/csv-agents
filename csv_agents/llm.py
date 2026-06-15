"""LLM model factory — reads config from .env."""

import json
import os

from agno.models.openai.like import OpenAILike
from dotenv import load_dotenv

load_dotenv()


def get_model() -> OpenAILike:
    extra_body_raw = os.getenv("OPENAI_EXTRA_BODY", "").strip()
    extra_body = json.loads(extra_body_raw) if extra_body_raw else {}
    return OpenAILike(
        id=os.getenv("OPENAI_MODEL_NAME", "gpt-4o"),
        base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
        api_key=os.getenv("OPENAI_API_KEY"),
        extra_body=extra_body,
    )
