"""
Application configuration loaded from environment variables.

For local development, create a .env file in the project root (see .env.example).
"""

import os
from functools import lru_cache
from typing import Optional

from dotenv import load_dotenv

# Load .env file if present (for local development)
load_dotenv()


class Settings:
    """Application settings loaded from environment variables."""

    # Database
    DATABASE_URL: str = os.getenv("DATABASE_URL") or "sqlite:///./telemetry.db"

    # OpenAI / LLM Judge
    OPENAI_API_KEY: Optional[str] = os.getenv("OPENAI_API_KEY")
    LLM_JUDGE_MODEL: str = os.getenv("LLM_JUDGE_MODEL") or "gpt-4.1-nano"

    @property
    def llm_judge_enabled(self) -> bool:
        """Check if LLM judge can run (API key is configured)."""
        return bool(self.OPENAI_API_KEY)


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# Convenience export for backward compatibility
settings = get_settings()
DATABASE_URL = settings.DATABASE_URL
