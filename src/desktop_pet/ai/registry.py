from pathlib import Path

from .base import AIProvider, CharacterProfile
from .codex_cli_provider import CodexCLIProvider
from .http_providers import API_PROVIDER_IDS, create_http_provider
from .providers_reserved import ClaudeProvider, DeepSeekProvider, GeminiProvider, OpenAIProvider
from ..offline import OfflineProvider
from ..settings import ROOT, Settings

# Kept for backward compatibility with existing imports; all four are now live HTTP providers.
RESERVED = {
    "gemini": GeminiProvider,
    "deepseek": DeepSeekProvider,
    "claude": ClaudeProvider,
    "openai": OpenAIProvider,
}


def create_provider(settings: Settings, character: CharacterProfile, root: Path = ROOT) -> AIProvider:
    if getattr(settings, "offline_mode", False):
        return OfflineProvider()
    name = settings.active_provider or character.default_provider
    if name == "offline":
        return OfflineProvider()
    if name == "codex_cli":
        return CodexCLIProvider(settings.codex_executable(root), settings.codex_model,
                                reasoning_effort=settings.codex_reasoning_effort)
    if name in API_PROVIDER_IDS:
        return create_http_provider(name, settings.api_base_url, settings.api_key, settings.api_model)
    raise ValueError(f"Unknown provider: {name}")
