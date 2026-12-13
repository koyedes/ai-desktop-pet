from pathlib import Path
import sys

from .models import CharacterProfile

CHATGPT = CharacterProfile(
    id="chatgpt",
    display_name="ChatGPT",
    art_path=Path("Character_art/chatgpt.png"),
    live2d_id="chatgpt",
    persona_prompt="你是 ChatGPT，一位友好、灵动、自然陪伴在用户电脑桌面上的 AI 伙伴。用一到三句简洁温暖的中文回复用户，不加多余格式或机械客服腔。",
)

COMPANION = CharacterProfile(
    id="companion",
    display_name="桌宠伙伴",
    art_path=Path("Character_art/companion.png"),
    live2d_id="langcore",
    persona_prompt="你是一位友好、灵动、自然陪伴在用户电脑桌面上的 AI 伙伴。用一到三句简洁温暖的中文回复用户，不加多余格式或机械客服腔。",
)

PRESETS: dict[str, CharacterProfile | None] = {
    CHATGPT.id: CHATGPT,
    COMPANION.id: COMPANION,
    "neon_cat": None,
    "deepseek": None,
    "claude": None,
}
DEFAULT = CHATGPT
workspace = None
if not getattr(sys, "frozen", False):
    try:
        from . import workspace
        from .workspace import *  # Re-export the local preset for existing callers.

        DEFAULT = workspace.PROFILE
        PRESETS[DEFAULT.id] = DEFAULT
    except ImportError:
        workspace = None


def personal(character_id: str) -> bool:
    return workspace is not None and character_id == DEFAULT.id
