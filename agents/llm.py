"""Thin LiteLLM wrapper: one structured call, model chosen by env var."""

import os

import litellm
from pydantic import BaseModel

# Vertex AI via LiteLLM (credentials from `gcloud auth application-default login`).
MODEL = os.getenv("AGENT_MODEL", "vertex_ai/gemini-3.5-flash")
LOCATION = os.getenv("VERTEXAI_LOCATION", "global")  # Gemini 3.x is served on global
TIMEOUT_S = float(os.getenv("AGENT_TIMEOUT_S", "60"))


async def structured[T: BaseModel](system: str, user: str, schema: type[T]) -> T:
    """Ask the model and parse its answer into `schema`. Raises on any failure."""
    response = await litellm.acompletion(
        model=MODEL,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        response_format=schema,
        timeout=TIMEOUT_S,
        vertex_location=LOCATION,
    )
    return schema.model_validate_json(response.choices[0].message.content)
