"""The backend's connection to the local language models (ai/llm.py, decisions.md D-052)."""

from functools import lru_cache

from ai.llm import OllamaClient
from app.core.config import get_settings


@lru_cache
def get_llm() -> OllamaClient:
    """One client for the whole app, built from the settings (OLLAMA_BASE_URL, LLM_MODEL, EMBED_MODEL)."""
    s = get_settings()
    return OllamaClient(s.ollama_base_url, s.llm_model, s.embed_model, timeout=s.llm_timeout_seconds,
                        think=s.llm_think)
