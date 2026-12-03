"""Factory for instantiating the configured AI provider."""

from app.ai.providers.base import AIProvider, ProviderUnavailableError
from app.ai.providers.mock import MockAIProvider
from app.core.config import Settings


def get_ai_provider(settings: Settings) -> AIProvider:
    """Create the configured AI provider without hardcoding vendor logic."""
    if settings.ai_provider == "mock":
        return MockAIProvider()
    if settings.ai_provider == "gemini":
        raise ProviderUnavailableError(
            "Gemini provider is scheduled for Phase 2/3 implementation. Use AI_PROVIDER=mock for Phase 0."
        )
    raise ProviderUnavailableError(f"Unsupported AI provider: {settings.ai_provider}")
