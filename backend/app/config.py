from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql://devassist:devassist@localhost:5432/devassist"

    groq_api_key: SecretStr | None = None
    llm_model: str = "openai/gpt-oss-120b"
    llm_fallback_model: str = "openai/gpt-oss-20b"
    model_timeout_s: float = 30.0

    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dim: int = 384
    # Calibrated 2026-12-13 against the seed corpus: documented queries score
    # 0.75+ at top-1, unrelated ones up to ~0.53. 0.60 sits between them.
    similarity_threshold: float = Field(default=0.60, ge=-1.0, le=1.0)
    # Calibrated 2026-12-13 against seed tickets: true duplicates score
    # 0.54+ (word_similarity), unrelated issues <=0.25. A missed duplicate is
    # safe (it reaches human approval); a false one hides a new issue, so the
    # threshold favours precision.
    duplicate_threshold: float = Field(default=0.40, ge=0.0, le=1.0)

    max_graph_steps: int = 8
    message_max_chars: int = 2000


@lru_cache
def get_settings() -> Settings:
    return Settings()
