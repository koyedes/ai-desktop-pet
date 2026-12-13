from dataclasses import dataclass, field, fields
import json
import os
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

from .characters.models import CharacterProfile
from .characters.presets import CHATGPT, COMPANION, DEFAULT
from .i18n import SUPPORTED_LANGUAGES
from .renderers.base import RendererKind
from .secrets import protect_secret, unprotect_secret

ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]
SIZES = {200: "小", 280: "中", 360: "大"}
CODEX_MODELS = [
    ("", "跟随默认"), ("gpt-6-luna", "6-luna 轻快"),
    ("gpt-6.2-sol", "6.2-sol 均衡"), ("gpt-6.3-astra", "6.3-astra 高配"),
]
REASONING_EFFORTS = [("", "跟随默认"), ("low", "快速 low"), ("medium", "标准 medium")]
DEFAULT_PATH = ROOT / "config/settings.json"
PROFILE_FIELDS: tuple[str, ...] = (
    "active_provider",
    "display_name",
    "custom_persona_prompt",
    "api_base_url",
    "api_key",
    "api_model",
    "codex_model",
    "codex_reasoning_effort",
)


@dataclass
class Settings:
    active_character: str = DEFAULT.id
    active_provider: str = "codex_cli"
    scale_height: int = 280
    locked: bool = False
    codex_path: str = ""
    codex_model: str = ""
    codex_reasoning_effort: str = ""
    antigravity_memory_path: str = ""
    art_dir: str = "Character_art"
    live2d_dist_dir: str = "vendor/langcore-live2d-studio/dist"
    history_dir: str = "data/history"
    memory_dir: str = "data/memory"
    state_dir: str = "data/state"
    display_name: str = ""
    custom_persona_prompt: str = ""
    api_base_url: str = ""
    api_key: str = field(default="", repr=False)
    api_model: str = ""
    setup_completed: bool = False
    prefetch_pat_replies: bool = True
    idle_breathing: bool = True
    care_reminder_minutes: int = 45
    auto_start: bool = False
    renderer_mode: str = "portrait_25d"
    gaze_tracking: bool = True
    language: str = "zh"
    offline_mode: bool = False
    character_profiles: dict[str, dict[str, str]] = field(default_factory=dict, repr=False)
    custom_characters: dict[str, dict[str, str]] = field(default_factory=dict)
    _path: Path = field(default=DEFAULT_PATH, init=False, repr=False, compare=False)

    @staticmethod
    def resolve_path(value: str, fallback: str, root: Path = ROOT) -> Path:
        """Resolve portable paths from the installation, independent of the working directory."""
        path = Path(os.path.expandvars(value.strip() or fallback)).expanduser()
        return path if path.is_absolute() else (root / path).resolve()

    def directory(self, key: str, root: Path = ROOT) -> Path:
        return self.resolve_path(getattr(self, key), getattr(Settings, key), root)

    def codex_executable(self, root: Path = ROOT) -> str:
        if not self.codex_path.strip():
            return ""
        return str(self.resolve_path(self.codex_path, "", root))

    @classmethod
    def factory_defaults(cls) -> "Settings":
        # Existing partial V4 files keep their original renderer when loaded.
        if getattr(sys, "frozen", False):
            return cls.release_defaults()
        return cls(renderer_mode="live2d")

    @classmethod
    def companion_defaults(cls) -> "Settings":
        return cls.release_defaults(COMPANION)

    @classmethod
    def release_defaults(cls, profile: CharacterProfile = CHATGPT) -> "Settings":
        # Background calls should be opt-in for a fresh installation.
        return cls(active_character=profile.id, display_name=profile.display_name,
                   renderer_mode="live2d", prefetch_pat_replies=False)

    def _validate(self) -> None:
        RendererKind(self.renderer_mode)
        if not isinstance(self.care_reminder_minutes, int) or not 0 <= self.care_reminder_minutes <= 35791:
            raise ValueError("Unsupported care reminder interval")
        if self.scale_height not in SIZES:
            raise ValueError(f"Unsupported scale_height: {self.scale_height}")
        if self.codex_reasoning_effort not in dict(REASONING_EFFORTS):
            raise ValueError(f"Unsupported reasoning effort: {self.codex_reasoning_effort}")
        if self.language not in SUPPORTED_LANGUAGES:
            raise ValueError(f"Unsupported language: {self.language}")

    def sync_active_profile(self) -> None:
        """Persist the active top-level AI/persona fields into character_profiles[active_character]."""
        bucket = dict(self.character_profiles.get(self.active_character, {}))
        for key in PROFILE_FIELDS:
            bucket[key] = str(getattr(self, key) or "")
        self.character_profiles[self.active_character] = bucket

    def profile_art_override(self, character_id: str) -> str:
        return str((self.character_profiles.get(character_id) or {}).get("art_file", "")).strip()

    def set_profile_art_override(self, character_id: str, art_file: str) -> None:
        bucket = dict(self.character_profiles.get(character_id, {}))
        bucket["art_file"] = art_file.strip()
        self.character_profiles[character_id] = bucket

    def switch_character(self, target_id: str, profile: CharacterProfile) -> None:
        """Save current character's binding, then load target character's independent binding."""
        if self.active_character == target_id:
            return
        self.sync_active_profile()
        self.active_character = target_id
        saved = self.character_profiles.get(target_id) or {}
        provider = (saved.get("active_provider") or "").strip()
        self.active_provider = provider if provider and provider != "offline" else profile.default_provider
        self.display_name = saved.get("display_name", "")
        self.custom_persona_prompt = saved.get("custom_persona_prompt", "")
        self.api_base_url = saved.get("api_base_url", "")
        self.api_key = saved.get("api_key", "")
        self.api_model = saved.get("api_model", "")
        self.codex_model = saved.get("codex_model", "")
        self.codex_reasoning_effort = saved.get("codex_reasoning_effort", "")

    @classmethod
    def load(cls, path: Path = DEFAULT_PATH) -> "Settings":
        if path.exists():
            raw = json.loads(path.read_text(encoding="utf-8-sig"))
            if isinstance(raw, dict):
                if isinstance(raw.get("api_key"), str):
                    raw["api_key"] = unprotect_secret(raw["api_key"])
                if raw.get("active_provider") == "offline":
                    raw["offline_mode"] = True
                    raw["active_provider"] = "codex_cli"
                profiles = raw.get("character_profiles")
                if isinstance(profiles, dict):
                    cleaned: dict[str, dict[str, str]] = {}
                    for cid, entry in profiles.items():
                        if isinstance(entry, dict):
                            copy = {k: str(v) for k, v in entry.items() if isinstance(k, str) and v is not None}
                            if copy.get("active_provider") == "offline":
                                copy["active_provider"] = ""
                            if copy.get("api_key"):
                                copy["api_key"] = unprotect_secret(copy["api_key"])
                            cleaned[str(cid)] = copy
                    raw["character_profiles"] = cleaned
            settings = cls(**raw)
        else:
            settings = cls.factory_defaults()
        settings._path = path
        settings._validate()
        return settings

    def save(self, path: Path | None = None) -> None:
        """Atomically replace the loaded file, or remember an explicit new path."""
        self._validate()
        if self.character_profiles:
            self.sync_active_profile()
        target = path or self._path
        target.parent.mkdir(parents=True, exist_ok=True)
        data = {f.name: getattr(self, f.name) for f in fields(self) if f.init}
        if data.get("api_key"):
            data["api_key"] = protect_secret(data["api_key"])
        if isinstance(data.get("character_profiles"), dict):
            encrypted_profiles: dict[str, dict[str, str]] = {}
            for cid, entry in data["character_profiles"].items():
                if isinstance(entry, dict):
                    copy = dict(entry)
                    if copy.get("api_key"):
                        copy["api_key"] = protect_secret(copy["api_key"])
                    encrypted_profiles[cid] = copy
            data["character_profiles"] = encrypted_profiles
        payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        with NamedTemporaryFile(dir=target.parent, delete=False) as temp:
            staging = Path(temp.name)
        try:
            staging.write_text(payload, encoding="utf-8")
            staging.replace(target)
            self._path = target
        finally:
            staging.unlink(missing_ok=True)
