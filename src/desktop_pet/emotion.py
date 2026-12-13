"""Dialogue metadata shared by live replies, cached pats and archived messages."""
from enum import Enum
import re


class Emotion(str, Enum):
    IDLE = "idle"
    HAPPY = "happy"
    SHY = "shy"
    CLINGY = "clingy"
    HUG = "hug"
    SLEEPY = "sleepy"


_TAG = re.compile(r"\[\s*(" + "|".join(e.value for e in Emotion) + r")\s*\]", re.I)
_HINTS = (
    (Emotion.SHY, ("害羞", "脸红", "发烫", "冒烟", "躲")),
    (Emotion.HUG, ("抱抱", "拥抱", "抱一下")),
    (Emotion.CLINGY, ("贴贴", "蹭", "黏着")),
    (Emotion.SLEEPY, ("困了", "打哈欠", "好困", "睡着")),
    (Emotion.HAPPY, ("开心", "嘿嘿", "摇尾巴", "喜欢")),
)


def parse_emotion(raw_text: str) -> tuple[Emotion, str]:
    text = raw_text.strip()
    tag = _TAG.match(text)
    if tag:
        return Emotion(tag[1].lower()), _TAG.sub("", text).strip()
    text = _TAG.sub("", text).strip()
    for emotion, hints in _HINTS:
        if any(hint in text for hint in hints):
            return emotion, text
    return Emotion.IDLE, text
