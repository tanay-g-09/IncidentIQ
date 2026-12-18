"""Central configuration. All values come from environment variables (see .env.example)."""
import os
from dataclasses import dataclass, field


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass
class Settings:
    database_url: str = field(default_factory=lambda: os.environ.get("DATABASE_URL", "sqlite:///./incidentiq.db"))
    api_token: str = field(default_factory=lambda: os.environ.get("API_TOKEN", ""))  # optional shared token
    cors_origins: str = field(default_factory=lambda: os.environ.get("CORS_ORIGINS", "http://localhost:5173"))

    # LLM provider (Groq, OpenAI-compatible endpoint)
    groq_api_key: str = field(default_factory=lambda: os.environ.get("GROQ_API_KEY", ""))
    llm_base_url: str = field(default_factory=lambda: os.environ.get("LLM_BASE_URL", "https://api.groq.com/openai/v1"))
    llm_model: str = field(default_factory=lambda: os.environ.get("LLM_MODEL", "llama-3.3-70b-versatile"))
    llm_timeout_s: int = field(default_factory=lambda: _int("LLM_TIMEOUT_S", 60))
    llm_max_retries: int = field(default_factory=lambda: _int("LLM_MAX_RETRIES", 3))
    llm_max_output_tokens: int = field(default_factory=lambda: _int("LLM_MAX_OUTPUT_TOKENS", 2000))

    # Hindsight
    hindsight_url: str = field(default_factory=lambda: os.environ.get("HINDSIGHT_URL", "http://localhost:8888"))
    hindsight_api_key: str = field(default_factory=lambda: os.environ.get("HINDSIGHT_API_KEY", ""))
    hindsight_bank: str = field(default_factory=lambda: os.environ.get("HINDSIGHT_BANK", "incidentiq-default"))
    hindsight_enabled: bool = field(default_factory=lambda: os.environ.get("HINDSIGHT_ENABLED", "true").lower() == "true")
    hindsight_timeout_s: int = field(default_factory=lambda: _int("HINDSIGHT_TIMEOUT_S", 60))
    recall_top_k: int = field(default_factory=lambda: _int("RECALL_TOP_K", 5))
    recall_max_tokens: int = field(default_factory=lambda: _int("RECALL_MAX_TOKENS", 2048))

    # Evidence / token budgets (configurable ceilings, tune with the eval set)
    max_evidence_bytes: int = field(default_factory=lambda: _int("MAX_EVIDENCE_BYTES", 200_000))
    max_evidence_per_incident: int = field(default_factory=lambda: _int("MAX_EVIDENCE_PER_INCIDENT", 5))
    max_signature_groups: int = field(default_factory=lambda: _int("MAX_SIGNATURE_GROUPS", 40))
    max_excerpt_chars: int = field(default_factory=lambda: _int("MAX_EXCERPT_CHARS", 300))


def get_settings() -> Settings:
    # Re-read each call so tests can monkeypatch the environment.
    return Settings()
