from .base import AIProvider, CharacterProfile, InteractionEvent


class ReservedProvider(AIProvider):
    def generate_reply(self, event: InteractionEvent, character: CharacterProfile) -> str:
        if event.type == "distill_memory":
            raise RuntimeError("请先配置 AI 后端")
        return f"这个伙伴还在准备中，先让{character.display_name}陪你吧～"


class GeminiProvider(ReservedProvider):
    """Gemini."""


class DeepSeekProvider(ReservedProvider):
    """DeepSeek."""


class ClaudeProvider(ReservedProvider):
    """Anthropic Claude."""


class OpenAIProvider(ReservedProvider):
    """OpenAI API."""
