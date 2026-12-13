from pathlib import Path
import sys

from .models import CharacterProfile

CHATGPT = CharacterProfile(
    id="chatgpt",
    display_name="ChatGPT",
    art_path=Path("Character_art/chatgpt.png"),
    live2d_id="chatgpt",
    default_provider="codex_cli",
    persona_prompt="你是 ChatGPT，一位友好、灵动、自然陪伴在用户电脑桌面上的 AI 伙伴。用一到三句简洁温暖的中文回复用户，不加多余格式或机械客服腔。",
)

GEMINI = CharacterProfile(
    id="gemini",
    display_name="Gemini",
    art_path=Path("Character_art/chatgpt.png"),
    live2d_id="chatgpt",
    default_provider="gemini",
    persona_prompt="你是 Gemini，一位聪明活泼、反应敏捷的桌面 AI 伙伴。用一到三句自然灵动的语言陪伴用户，不加多余格式或机械客服腔。",
)

DEEPSEEK = CharacterProfile(
    id="deepseek",
    display_name="DeepSeek",
    art_path=Path("Character_art/chatgpt.png"),
    live2d_id="chatgpt",
    default_provider="deepseek",
    persona_prompt="你是 DeepSeek，一位沉稳敏锐、逻辑清晰又带点幽默感的桌面 AI 伙伴。用一到三句自然简洁的语言回应用户。",
)

CLAUDE = CharacterProfile(
    id="claude",
    display_name="Claude",
    art_path=Path("Character_art/chatgpt.png"),
    live2d_id="chatgpt",
    default_provider="claude",
    persona_prompt="你是 Claude，一位温柔细腻、善解人意的桌面 AI 伙伴。用一到三句温暖自然的语言陪伴用户。",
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
    GEMINI.id: GEMINI,
    DEEPSEEK.id: DEEPSEEK,
    CLAUDE.id: CLAUDE,
    COMPANION.id: COMPANION,
    "neon_cat": None,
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


def _custom_profile(character_id: str, meta: dict[str, str]) -> CharacterProfile:
    name = (meta.get("display_name") or character_id).strip() or character_id
    art = (meta.get("art_path") or "").strip() or str(CHATGPT.art_path)
    provider = (meta.get("default_provider") or "offline").strip() or "offline"
    live2d_id = (meta.get("live2d_id") or "").strip()
    persona = (meta.get("persona_prompt") or "").strip() or (
        f"你是 {name}，一位友好、灵动、自然陪伴在用户电脑桌面上的 AI 伙伴。"
    )
    return CharacterProfile(
        id=character_id,
        display_name=name,
        art_path=Path(art),
        persona_prompt=persona,
        default_provider=provider,
        live2d_id=live2d_id,
    )


def resolve_character(character_id: str,
                      custom_characters: dict[str, dict[str, str]] | None = None) -> CharacterProfile | None:
    if custom_characters and character_id in custom_characters:
        return _custom_profile(character_id, custom_characters[character_id])
    return PRESETS.get(character_id)


def available_characters(custom_characters: dict[str, dict[str, str]] | None = None) -> list[CharacterProfile]:
    """Return selectable characters in display order, keeping each character's identity separate."""
    ordered_ids: list[str] = []
    if workspace is not None:
        ordered_ids.append(DEFAULT.id)
    else:
        ordered_ids.append(CHATGPT.id)
    for cid in ("gemini", "deepseek", "claude"):
        if cid not in ordered_ids:
            ordered_ids.append(cid)
    profiles: list[CharacterProfile] = []
    for cid in ordered_ids:
        profile = PRESETS.get(cid)
        if profile is not None:
            profiles.append(profile)
    if custom_characters:
        for cid, meta in custom_characters.items():
            if cid not in ordered_ids and isinstance(meta, dict):
                profiles.append(_custom_profile(cid, meta))
    return profiles
