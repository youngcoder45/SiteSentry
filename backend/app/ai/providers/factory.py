"""Factory for instantiating the configured AI provider."""

from app.ai.providers.base import AIProvider, ProviderUnavailableError
from app.ai.providers.gemini import GeminiAIProvider
from app.ai.providers.mock import MockAIProvider
from app.core.config import Settings


def get_ai_provider(settings: Settings) -> AIProvider:
    """Create the configured AI provider without hardcoding vendor logic."""
    if settings.ai_provider == "mock":
        return MockAIProvider()
    if settings.ai_provider == "gemini":
        provider = GeminiAIProvider(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            timeout_seconds=settings.ai_timeout_seconds,
        )
        if not settings.gemini_api_key:
            raise ProviderUnavailableError(
                "GEMINI_API_KEY is not set; configure GEMINI_API_KEY or use AI_PROVIDER=mock."
            )
        return provider
    raise ProviderUnavailableError(f"Unsupported AI provider: {settings.ai_provider}")
