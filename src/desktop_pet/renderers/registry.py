from pathlib import Path

from .base import RendererKind
from .web_stage import IkiRenderer, Live2DRenderer, WebStageAdapter

RENDERERS = [
    ("portrait_25d", "2.5D 灵动"),
    ("iki", "Iki 骨骼 (预留)"),
    ("live2d", "Live2D"),
]


def web_stage(mode: str, character_dir: Path, *, dist: Path | None = None,
              character_id: str = "") -> WebStageAdapter | None:
    if mode == RendererKind.LIVE2D.value:
        return Live2DRenderer(character_dir, dist=dist, character_id=character_id)
    return IkiRenderer(character_dir) if RendererKind(mode) is RendererKind.IKI else None


def model_notice(stage: WebStageAdapter, character_id: str) -> str:
    folder = stage.model_dir.as_posix() + "/"
    path = stage.available_model_path()
    if isinstance(stage, Live2DRenderer):
        return f"Live2D 暂不可用，先用 2.5D 陪你～\n{folder}\n请检查 Studio dist 和 Qt WebEngine。"
    if path is None:
        return f"请把 {stage.pattern} 放到这里～\n{folder}"
    return f"找到 {path.name} 啦！引擎还在准备中，先用 2.5D 陪你～"
