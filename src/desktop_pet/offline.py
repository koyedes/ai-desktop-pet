"""Offline companion mode: automatic detection, tiered presets, local cache, and fallback chat."""
from __future__ import annotations

import json
import logging
from pathlib import Path
import random
import re

from .ai.base import AIProvider, CharacterProfile, InteractionEvent
from .ai.http_providers import API_PROVIDER_IDS, api_is_configured
from .health import codex_status
from .i18n import normalize_lang, tr
from .memory.importer import validate_id, write_snapshot
from .settings import ROOT, Settings
from .state import CompanionState
from .zones import TouchZone

RESERVED_PROVIDERS = frozenset({"gemini", "deepseek", "claude", "openai"})
MAX_CACHED_PAT_REPLIES = 20

# Tiered head-pat replies by affinity tier (0=Lv.1 .. 3=Lv.4).
# Each entry carries an emotion tag so Live2D and 2.5D renderers react naturally.
HEAD_PAT_TIERS: tuple[tuple[str, ...], ...] = (
    (
        "[happy] 嘿嘿，谢谢你的摸摸～",
        "[happy] 嗯～轻轻摸头感觉好放松呀。",
        "[shy] 呀，突然摸头有点害羞呢…",
        "[happy] {name}收到你的问候啦！",
    ),
    (
        "[happy] 今天的摸摸也很温柔呢～",
        "[clingy] 嘿嘿，感觉我们越来越熟络啦！",
        "[happy] 再多摸一下下也可以哦～",
        "[shy] 被你这么揉头发，心情一下子就亮起来了。",
    ),
    (
        "[clingy] 蹭蹭手心～最喜欢被你摸头啦！",
        "[happy] 只要你在身边，离线也能玩得很开心～",
        "[clingy] 嘿嘿，这一下摸得刚刚好，好舒服呀～",
        "[hug] 贴贴～今天也要一起加油哦！",
    ),
    (
        "[hug] 专属羁绊达成！随时都可以来揉揉{name}哦～",
        "[clingy] 只要听到你的动静，我就忍不住想往你手心蹭～",
        "[happy] 哪怕不连网，我也会一直乖乖守在桌面陪你的！",
        "[hug] 最喜欢你啦，今天也把满满的好运分给你～",
    ),
)

HEAD_PAT_TIERS_JA: tuple[tuple[str, ...], ...] = (
    (
        "[happy] えへへ、なでなでありがとう～",
        "[happy] ん～優しくなでられると落ち着くね。",
        "[shy] きゃっ、急になでられるとちょっと照れるな…",
        "[happy] {name}、ちゃんとなでなで受け取ったよ！",
    ),
    (
        "[happy] 今日のなでなでもとっても優しいね～",
        "[clingy] えへへ、どんどん仲良くなってきた気がする！",
        "[happy] もう少しなでてくれてもいいんだよ～",
        "[shy] そうやって撫でられると、一気に元気が出ちゃう。",
    ),
    (
        "[clingy] 手のひらにすりすり～なでなで大好き！",
        "[happy] オフラインでも、君がそばにいれば楽しいよ～",
        "[clingy] えへへ、ちょうどいい力加減…気持ちいい～",
        "[hug] ぎゅーっ！今日も一緒にがんばろうね！",
    ),
    (
        "[hug] 特別な絆だね！いつでも{name}を甘やかしていいよ～",
        "[clingy] 君の気配がすると、ついすりすりしたくなっちゃう～",
        "[happy] ネットに繋がってなくても、ずっとここで見守ってるからね！",
        "[hug] だーいすき！今日もいっぱいの幸運を分けてあげる～",
    ),
)

HEAD_PAT_TIERS_EN: tuple[tuple[str, ...], ...] = (
    (
        "[happy] Hehe, thanks for the head pat~",
        "[happy] Mmm~ gentle pats feel so relaxing!",
        "[shy] Eep, a sudden head pat makes me a little shy…",
        "[happy] {name} received your head pat loud and clear!",
    ),
    (
        "[happy] Your pats are extra gentle today~",
        "[clingy] Hehe, I feel like we're getting closer already!",
        "[happy] You can pat me a little longer if you want~",
        "[shy] Getting my head patted instantly brightens my mood.",
    ),
    (
        "[clingy] Nuzzles into your palm~ I love your head pats!",
        "[happy] Even offline, hanging out with you is the best~",
        "[clingy] Hehe, that's the perfect spot… so cozy~",
        "[hug] Snuggle time~ let's do our best today!",
    ),
    (
        "[hug] Soulbound unlocked! You can pat {name} anytime you want~",
        "[clingy] Whenever you're around, I can't help leaning in for pats~",
        "[happy] Even without AI or internet, I'll always stay right here with you!",
        "[hug] You're my favorite! Sending tons of good luck your way today~",
    ),
)

HEAD_PAT_BY_LANG = {
    "zh": HEAD_PAT_TIERS,
    "ja": HEAD_PAT_TIERS_JA,
    "en": HEAD_PAT_TIERS_EN,
}

# Extra affinity-unlocked lines per touch zone (tiers 1..3).
ZONE_AFFINITY_BONUS: dict[TouchZone, tuple[tuple[str, ...], ...]] = {
    TouchZone.HORN: (
        ("轻一点嘛，这里超敏感的～",),
        ("哼哼，只有你才被允许碰这里哦～",),
        ("被你轻轻碰到，心都化了一半啦…",),
    ),
    TouchZone.CHEEK: (
        ("软软的吧？给你捏一下下～",),
        ("蹭蹭你的指尖～暖呼呼的！",),
        ("贴贴脸颊！这是专属羁绊的特权哦～",),
    ),
    TouchZone.WING: (
        ("舒展一下，精神满满啦！",),
        ("轻轻扇一扇，把疲惫都吹走～",),
        ("随时待命，想飞去哪儿我都陪你！",),
    ),
    TouchZone.CHEST: (
        ("心跳有点快呀，别逗我啦～",),
        ("嗯嗯，我一直都在认真听你说呢。",),
        ("靠得这么近，是想给{name}一个拥抱吗？",),
    ),
    TouchZone.TAIL: (
        ("抓到尾巴啦！不许欺负我～",),
        ("尾巴摇呀摇，被你逗得藏不住开心啦～",),
        ("偷偷缠住你的手腕，不许走远哦～",),
    ),
    TouchZone.LEG: (
        ("起来活动一下肩颈吧，别一直盯着屏幕哦～",),
        ("一起伸个大大的懒腰，状态拉满！",),
        ("陪你走过这么多天，默契值已经满分啦！",),
    ),
}

OFFLINE_CHAT_RULES: tuple[tuple[re.Pattern[str], tuple[str, ...]], ...] = (
    (re.compile(r"早安|早上好|早呀|上午好|good\s*morning", re.I), (
        "[happy] 早安呀！新的一天也要元气满满哦～",
        "[happy] 早上好！{name}已经精神抖擞地在桌面等你啦～",
    )),
    (re.compile(r"晚安|睡了|睡觉|好梦|good\s*night", re.I), (
        "[clingy] 晚安好梦～{name}会乖乖守在桌面等明天见你哦。",
        "[happy] 辛苦一天啦，快去好好休息吧，晚安～",
    )),
    (re.compile(r"你好|哈喽|嗨|hello|hi|在吗|在不在", re.I), (
        "[happy] 在的在的！虽然现在是离线陪伴模式，但我一直都在哦～",
        "[happy] 嗨呀！随时可以摸摸我，或者在设置里接上 AI 跟我深聊～",
    )),
    (re.compile(r"累|疲惫|困|难过|不开心|郁闷|压力|烦", re.I), (
        "[hug] 抱抱你～累了就先歇一会儿，喝口温水，{name}在这里陪着你呢。",
        "[clingy] 辛苦啦…深呼吸一下，把烦恼先放一边，摸摸我充点电吧～",
    )),
    (re.compile(r"开心|高兴|棒|成功|爽|哈哈|耶", re.I), (
        "[happy] 哇，听起来超棒的！你的好心情也传染给我啦～",
        "[hug] 耶！为你鼓掌，今天也是闪闪发光的一天！",
    )),
    (re.compile(r"喜欢|爱|可爱|漂亮|好看|乖|夸", re.I), (
        "[shy] 呀…突然被这么夸，{name}都要脸红啦～",
        "[clingy] 嘿嘿，被你喜欢是我最开心的事啦！",
    )),
    (re.compile(r"好感|亲密|等级|羁绊|摸了多少", re.I), (
        "[happy] 我们现在是「{level}」啦，累计摸头 {pats} 次、互动 {total} 次哦～",
    )),
    (re.compile(r"谢谢|感谢|辛苦|thx|thanks", re.I), (
        "[happy] 不用客气呀，能陪在你身边我就很开心啦～",
        "[clingy] 嘿嘿，咱们之间还说什么谢谢嘛～",
    )),
    (re.compile(r"离线|连不上|ai|配置|设置|模型", re.I), (
        "[happy] 当前处于离线陪伴模式，触摸、好感度和本地记录都能正常用哦～点右上角「离线中」小徽章就能随时配置 AI！",
    )),
)

OFFLINE_CHAT_FALLBACKS: tuple[str, ...] = (
    "[happy] {name}收到啦！现在是离线陪伴模式，虽然不能自由长聊，但我会一直陪着你哦～",
    "[clingy] 嗯嗯，我都记在心里啦～点右上角「离线中」徽章接入 AI 后就能解锁完整对话哦！",
    "[happy] 离线的时候也可以多摸摸我攒好感度呀，目前我们已经是「{level}」啦～",
    "[shy] 嘿嘿，虽然暂时没连上 AI，但被你叫名字的感觉还是很开心呢～",
)

OFFLINE_CHAT_RULES_JA: tuple[tuple[re.Pattern[str], tuple[str, ...]], ...] = (
    (re.compile(r"おはよう|朝|早安|good\s*morning", re.I), (
        "[happy] おはよう！今日も元気いっぱい過ごそうね～",
        "[happy] おはよっ！{name}はデスクトップで待ってたよ～",
    )),
    (re.compile(r"おやすみ|寝る|眠い|晚安|good\s*night", re.I), (
        "[clingy] おやすみなさい～{name}はここでいい夢を見守ってるね。",
        "[happy] 今日もお疲れさま！ゆっくり休んでね、おやすみ～",
    )),
    (re.compile(r"こんにちは|やあ|ハロー|hello|hi|いる", re.I), (
        "[happy] はーい！オフライン中だけど、ちゃんとそばにいるよ～",
    )),
    (re.compile(r"疲れ|つかれ|しんどい|悲しい|つらい|ストレス", re.I), (
        "[hug] ぎゅーっ…疲れたら少し休もうね、{name}がそばにいるよ。",
    )),
    (re.compile(r"好き|すき|かわいい|可愛い|えらい|すごい", re.I), (
        "[shy] きゃっ…急に褒められると{name}照れちゃうよ～",
    )),
    (re.compile(r"好感|レベル|絆|何回|なで", re.I), (
        "[happy] 今の絆は「{level}」だよ！なでなで {pats} 回、ふれあい合計 {total} 回～",
    )),
)

OFFLINE_CHAT_FALLBACKS_JA: tuple[str, ...] = (
    "[happy] {name}、ちゃんと聞いたよ！今はオフラインお供モードだけど、ずっとそばにいるね～",
    "[clingy] 右上の「オフライン」バッジから AI を設定すれば、もっと自由におしゃべりできるよ！",
    "[happy] オフライン中でもなでなでで好感度が上がるよ～今は「{level}」だね！",
)

OFFLINE_CHAT_RULES_EN: tuple[tuple[re.Pattern[str], tuple[str, ...]], ...] = (
    (re.compile(r"good\s*morning|morning|mornin", re.I), (
        "[happy] Good morning! Let's make today a bright and happy one~",
        "[happy] Morning! {name} is all ready to cheer you on from your desktop~",
    )),
    (re.compile(r"good\s*night|sleep|bedtime|nighty", re.I), (
        "[clingy] Good night~ {name} will keep watch while you get some sweet rest.",
        "[happy] You worked hard today! Rest well and sweet dreams~",
    )),
    (re.compile(r"\b(hi|hello|hey|yo|here)\b", re.I), (
        "[happy] Hey there! I'm in offline companion mode right now, but I'm always here for you~",
    )),
    (re.compile(r"tired|sad|stress|exhausted|down|upset", re.I), (
        "[hug] Big hug~ Take a quick breather and drink some water, {name} is right beside you.",
    )),
    (re.compile(r"cute|love|like|pretty|adorable|good job", re.I), (
        "[shy] Eep… hearing that out of nowhere makes {name} blush~",
    )),
    (re.compile(r"bond|affinity|level|pat|stats", re.I), (
        "[happy] Our bond is '{level}'! {pats} head pats and {total} interactions so far~",
    )),
)

OFFLINE_CHAT_FALLBACKS_EN: tuple[str, ...] = (
    "[happy] {name} heard you! We're in offline mode right now, but I'm still happily keeping you company~",
    "[clingy] Click the cute 'Offline' badge at the top-right anytime to connect an AI for full chats!",
    "[happy] You can still pat me offline to level up our bond—currently '{level}'~",
)


def is_offline_mode(settings: Settings, root: Path = ROOT) -> bool:
    """Return True when global offline mode is enabled OR the active backend is unavailable."""
    if getattr(settings, "offline_mode", False):
        return True
    provider = (settings.active_provider or "").strip()
    if provider == "offline":
        return True
    if provider in API_PROVIDER_IDS:
        return not api_is_configured(provider, settings.api_base_url, settings.api_key, settings.api_model)
    if provider == "codex_cli":
        return codex_status(settings, root) is None
    return True


def offline_reason(settings: Settings, root: Path = ROOT, *, lang: str | None = None) -> str:
    code = normalize_lang(lang or settings.language)
    if getattr(settings, "offline_mode", False) or (settings.active_provider or "").strip() == "offline":
        return tr("offline.reason.explicit", code)
    provider = (settings.active_provider or "").strip()
    if provider in API_PROVIDER_IDS:
        return tr("offline.reason.api_missing", code)
    if provider == "codex_cli" and codex_status(settings, root) is None:
        return tr("offline.reason.no_codex", code)
    return tr("offline.reason.default", code)


def affinity_tier(state: CompanionState) -> int:
    return sum(state.affinity_points >= threshold for threshold in (20, 60, 150))


def _pick_non_repeating(options: tuple[str, ...], last_reply: str = "") -> str:
    if len(options) > 1 and last_reply:
        filtered = tuple(item for item in options if item != last_reply)
        if filtered:
            return random.choice(filtered)
    return random.choice(options)


def pick_pat_reply(character_name: str, state: CompanionState, *,
                   last_reply: str = "", lang: str = "zh") -> str:
    code = normalize_lang(lang)
    tiers = HEAD_PAT_BY_LANG[code]
    tier = affinity_tier(state)
    pool = tiers[tier] if tier == 0 else tiers[tier] + tiers[tier - 1][:2]
    formatted = tuple(line.format(name=character_name) for line in pool)
    return _pick_non_repeating(formatted, last_reply)


def pick_zone_reply(zone: TouchZone, character_name: str, state: CompanionState,
                    base_replies: tuple[str, ...], *, last_reply: str = "", lang: str = "zh") -> str:
    code = normalize_lang(lang)
    tier = affinity_tier(state)
    extras: list[str] = list(base_replies)
    if code == "zh":
        bonuses = ZONE_AFFINITY_BONUS.get(zone, ())
        for idx in range(min(tier, len(bonuses))):
            extras.extend(bonuses[idx])
    formatted = tuple(line.format(name=character_name) for line in extras)
    return _pick_non_repeating(formatted, last_reply)


def offline_chat_reply(text: str, character_name: str, state: CompanionState, *,
                       last_reply: str = "", lang: str = "zh") -> str:
    code = normalize_lang(lang)
    total = state.pat_count + state.chat_count + state.poke_count
    values = {
        "name": character_name,
        "level": state.affinity_label(code),
        "pats": state.pat_count,
        "total": total,
    }
    rules = {"zh": OFFLINE_CHAT_RULES, "ja": OFFLINE_CHAT_RULES_JA, "en": OFFLINE_CHAT_RULES_EN}[code]
    fallbacks = {
        "zh": OFFLINE_CHAT_FALLBACKS,
        "ja": OFFLINE_CHAT_FALLBACKS_JA,
        "en": OFFLINE_CHAT_FALLBACKS_EN,
    }[code]
    for pattern, replies in rules:
        if pattern.search(text):
            formatted = tuple(line.format(**values) for line in replies)
            return _pick_non_repeating(formatted, last_reply)
    formatted = tuple(line.format(**values) for line in fallbacks)
    return _pick_non_repeating(formatted, last_reply)


class PatReplyCache:
    """Disk-backed FIFO cache so previously prefetched head-pat replies remain usable offline."""

    def __init__(self, character_id: str, directory: Path | None) -> None:
        validate_id(character_id)
        self.character_id = character_id
        self.directory = directory
        self.path = (directory / f"{character_id}_pat_cache.json") if directory is not None else None
        self._items: list[str] = []
        self.load()

    def __len__(self) -> int:
        return len(self._items)

    def load(self) -> None:
        self._items = []
        if self.path is None or not self.path.is_file():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            logging.warning("Could not read local pat reply cache")
            return
        if isinstance(raw, list):
            self._items = [item.strip() for item in raw if isinstance(item, str) and item.strip()][
                -MAX_CACHED_PAT_REPLIES:
            ]

    def _save(self) -> None:
        if self.path is None:
            return
        try:
            write_snapshot(self.path, json.dumps(self._items, ensure_ascii=False, indent=2) + "\n")
        except OSError:
            logging.warning("Could not save local pat reply cache")

    def push(self, reply: str) -> None:
        cleaned = reply.strip()
        if not cleaned:
            return
        self._items.append(cleaned)
        if len(self._items) > MAX_CACHED_PAT_REPLIES:
            self._items = self._items[-MAX_CACHED_PAT_REPLIES:]
        self._save()

    def pop(self) -> str | None:
        if not self._items:
            return None
        reply = self._items.pop(0)
        self._save()
        return reply

    def clear(self) -> None:
        self._items.clear()
        self._save()


class OfflineProvider(AIProvider):
    """Zero-dependency local provider used in explicit offline companion mode."""

    def generate_reply(self, event: InteractionEvent, character: CharacterProfile) -> str:
        state = CompanionState()
        if event.type == "head_pat":
            return pick_pat_reply(character.display_name, state)
        return offline_chat_reply(event.user_text, character.display_name, state)
