import os

from ai.gemini import GeminiProvider
from ai.provider import ChatProvider, OpenAICompatibleProvider


def get_analysis_provider() -> ChatProvider:
    if os.getenv("GEMINI_API_KEY") or os.getenv("GEMINI_MODEL"):
        return GeminiProvider.from_env()
    return OpenAICompatibleProvider.from_env()
