"""Fine-grained 2D touch zones mapped to the portrait."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .emotion import Emotion
from .characters.presets import personal, workspace


class TouchZone(str, Enum):
    HORN = "horn"
    HEAD = "head"
    CHEEK = "cheek"
    WING = "wing"
    CHEST = "chest"
    TAIL = "tail"
    LEG = "leg"


@dataclass(frozen=True)
class ZoneReaction:
    zone: TouchZone
    label: str
    emotion: Emotion
    motion: str
    replies: tuple[str, ...]


ZONE_REACTIONS = {
    TouchZone.HORN: ZoneReaction(TouchZone.HORN, "发梢", Emotion.SHY, "dodge",
                                 ("头发有点乱，帮我理理吧～", "嘿，碰到发梢啦！")),
    TouchZone.CHEEK: ZoneReaction(TouchZone.CHEEK, "脸颊", Emotion.CLINGY, "poke",
                                  ("嘿嘿，有点痒～", "给你一个笑脸！")),
    TouchZone.WING: ZoneReaction(TouchZone.WING, "肩膀", Emotion.HAPPY, "poke",
                                 ("肩膀放松一下，咱们一起伸个懒腰吧。", "收到，给你加个油！")),
    TouchZone.CHEST: ZoneReaction(TouchZone.CHEST, "上衣", Emotion.SHY, "poke",
                                  ("找{name}有什么事吗？", "慢慢说，我在听。")),
    TouchZone.TAIL: ZoneReaction(TouchZone.TAIL, "身侧", Emotion.SHY, "dodge",
                                 ("哎呀，差点没躲开！", "我往旁边挪一点～")),
    TouchZone.LEG: ZoneReaction(TouchZone.LEG, "小腿", Emotion.HAPPY, "poke",
                                ("一起活动一下吧！", "休息一会儿，走两步吧。")),
}
_LOCAL = workspace.zone_reactions() if workspace else {}


def reactions_for(character_id: str) -> dict[TouchZone, ZoneReaction]:
    return _LOCAL if personal(character_id) else ZONE_REACTIONS


def detect_zone(nx: float, ny: float) -> TouchZone | None:
    """Map normalized (0..1, 0..1) coordinates on the visible portrait to a touch zone."""
    if not (0.0 <= nx <= 1.0 and 0.0 <= ny <= 1.0):
        return None
    if ny < 0.21:
        if nx < 0.42 or nx > 0.58:
            return TouchZone.HORN
        return TouchZone.HEAD
    if ny < 0.27:
        if 0.28 <= nx <= 0.72:
            return TouchZone.HEAD
        return TouchZone.HORN
    if ny < 0.41:
        if 0.24 <= nx <= 0.76:
            return TouchZone.CHEEK
        if ny >= 0.35:
            return TouchZone.WING
        return None
    if ny < 0.64:
        if nx < 0.30 or nx > 0.70:
            return TouchZone.WING
        return TouchZone.CHEST
    if ny <= 0.92 and nx > 0.66:
        return TouchZone.TAIL
    return TouchZone.LEG
