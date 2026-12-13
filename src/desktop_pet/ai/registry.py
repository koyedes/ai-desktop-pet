from pathlib import Path

from .base import AIProvider, CharacterProfile
from .codex_cli_provider import CodexCLIProvider
from .providers_reserved import ClaudeProvider, DeepSeekProvider, GeminiProvider, OpenAIProvider
from ..offline import OfflineProvider
from ..settings import ROOT, Settings

RESERVED = {
    "gemini": GeminiProvider,
    "deepseek": DeepSeekProvider,
    "claude": ClaudeProvider,
    "openai": OpenAIProvider,
}


def create_provider(settings: Settings, character: CharacterProfile, root: Path = ROOT) -> AIProvider:
    name = settings.active_provider or character.default_provider
    if name == "offline":
        return OfflineProvider()
    if name == "codex_cli":
        return CodexCLIProvider(settings.codex_executable(root), settings.codex_model,
                                reasoning_effort=settings.codex_reasoning_effort)
    if name in RESERVED:
        return RESERVED[name]()
    raise ValueError(f"Unknown provider: {name}")
