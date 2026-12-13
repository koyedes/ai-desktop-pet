"""Lightweight trilingual (zh / ja / en) localization for the desktop pet UI and offline lines."""
from __future__ import annotations

SUPPORTED_LANGUAGES: tuple[str, ...] = ("zh", "ja", "en")
LANGUAGES: list[tuple[str, str]] = [
    ("zh", "简体中文"),
    ("ja", "日本語"),
    ("en", "English"),
]

_STRINGS: dict[str, dict[str, str]] = {
    # ── Dock & Tray ──
    "dock.chat": {"zh": "聊天", "ja": "チャット", "en": "Chat"},
    "dock.pat": {"zh": "摸摸头", "ja": "なでなで", "en": "Head Pat"},
    "dock.settings": {"zh": "设置与模型", "ja": "設定とモデル", "en": "Settings"},
    "dock.lock": {"zh": "锁定位置", "ja": "位置をロック", "en": "Lock Position"},
    "dock.unlock": {"zh": "解锁位置", "ja": "ロック解除", "en": "Unlock Position"},
    "dock.quit": {"zh": "退出桌宠", "ja": "終了する", "en": "Quit"},
    "tray.show_settings": {"zh": "显示/打开设置", "ja": "設定を開く", "en": "Show / Settings"},
    "tray.config_center": {"zh": "配置中心", "ja": "設定センター", "en": "Config Center"},
    "tray.switch_character": {"zh": "切换角色", "ja": "キャラ切替", "en": "Switch Character"},
    "tray.quit": {"zh": "退出", "ja": "終了", "en": "Quit"},

    # ── Offline Badge ──
    "offline.badge": {"zh": "离线中", "ja": "オフライン", "en": "Offline"},
    "offline.badge_hint": {
        "zh": "{reason}\n点击可前往配置 AI",
        "ja": "{reason}\nクリックして AI 設定を開く",
        "en": "{reason}\nClick to configure AI",
    },
    "offline.reason.explicit": {
        "zh": "已启用纯离线陪伴模式（触摸、好感度与本地记录正常可用）",
        "ja": "オフラインお供モード中（タッチ・好感度・ローカル履歴は利用可能）",
        "en": "Offline companion mode active (touch, bond & local history work normally)",
    },
    "offline.reason.reserved": {
        "zh": "当前所选 API 接口预留中，已自动切换为离线陪伴模式",
        "ja": "選択中の API は準備中のため、オフラインモードで動作中です",
        "en": "Selected API backend is coming soon; using offline companion mode",
    },
    "offline.reason.api_missing": {
        "zh": "当前所选在线 API 尚未填写密钥，已自动切换为离线陪伴模式",
        "ja": "オンライン API キーが未設定のため、オフラインモードで動作中です",
        "en": "Online API key not set yet; using offline companion mode",
    },
    "offline.reason.no_codex": {
        "zh": "未检测到本地 AI 终端，已自动切换为离线陪伴模式",
        "ja": "ローカル AI CLI が見つからないため、オフラインモードで動作中です",
        "en": "Local AI CLI not found; switched to offline companion mode",
    },
    "offline.reason.default": {
        "zh": "当前处于离线陪伴模式",
        "ja": "オフラインお供モード中",
        "en": "Offline companion mode",
    },

    # ── Affinity Levels ──
    "affinity.0": {"zh": "Lv.1 初见", "ja": "Lv.1 はじめまして", "en": "Lv.1 New Friend"},
    "affinity.1": {"zh": "Lv.2 熟络", "ja": "Lv.2 なかよし", "en": "Lv.2 Familiar"},
    "affinity.2": {"zh": "Lv.3 贴贴", "ja": "Lv.3 ぴったり", "en": "Lv.3 Close"},
    "affinity.3": {"zh": "Lv.4 专属羁绊", "ja": "Lv.4 特別な絆", "en": "Lv.4 Soulbound"},
    "popover.bond": {
        "zh": "♥ {level} · 摸头 {pats}",
        "ja": "♥ {level} · なで {pats}回",
        "en": "♥ {level} · Pats {pats}",
    },

    # ── Quick Settings Popover ──
    "popover.title": {"zh": "快捷设置", "ja": "クイック設定", "en": "Quick Settings"},
    "popover.quota_title": {"zh": "本机订阅额度", "ja": "ローカル利用枠", "en": "Local Quota"},
    "popover.quota_empty": {"zh": "暂无数据", "ja": "データなし", "en": "No Data"},
    "popover.quota_refresh": {"zh": "刷新额度", "ja": "利用枠を更新", "en": "Refresh Quota"},
    "popover.section_interact": {"zh": "陪伴互动", "ja": "お供アクション", "en": "Companion"},
    "popover.toggle.prefetch": {"zh": "极速摸头缓存", "ja": "なで反応キャッシュ", "en": "Fast Pat Cache"},
    "popover.toggle.breath": {"zh": "呼吸微动", "ja": "呼吸モーション", "en": "Idle Breathing"},
    "popover.toggle.gaze": {"zh": "鼠标追随", "ja": "視線追従", "en": "Gaze Tracking"},
    "popover.toggle.care": {"zh": "久坐喝水提醒", "ja": "休憩リマインダー", "en": "Break Reminder"},
    "popover.toggle.autostart": {"zh": "开机自启", "ja": "自動起動", "en": "Auto-Start"},
    "popover.section_renderer": {"zh": "渲染引擎", "ja": "描画エンジン", "en": "Renderer"},
    "popover.renderer.portrait_25d": {"zh": "2.5D 灵动", "ja": "2.5D モーション", "en": "2.5D Motion"},
    "popover.renderer.iki": {"zh": "Iki 骨骼", "ja": "Iki ボーン", "en": "Iki Rig"},
    "popover.renderer.live2d": {"zh": "Live2D", "ja": "Live2D", "en": "Live2D"},
    "popover.section_size": {"zh": "桌宠尺寸", "ja": "サイズ", "en": "Pet Size"},
    "popover.size.200": {"zh": "小 200", "ja": "小 200", "en": "S 200"},
    "popover.size.280": {"zh": "中 280", "ja": "中 280", "en": "M 280"},
    "popover.size.360": {"zh": "大 360", "ja": "大 360", "en": "L 360"},
    "popover.open_center": {"zh": "🛠️ 打开完整配置中心", "ja": "🛠️ 詳細設定センターを開く", "en": "🛠️ Open Full Config Center"},

    # ── Chat Panel ──
    "chat.window_title": {"zh": "和{name}聊天", "ja": "{name}とチャット", "en": "Chat with {name}"},
    "chat.placeholder": {"zh": "和{name}说点什么…", "ja": "{name}に話しかける…", "en": "Say something to {name}…"},
    "chat.new_session": {"zh": "新对话", "ja": "新規", "en": "New"},
    "chat.distill": {"zh": "✨ 记精华", "ja": "✨ 要約記憶", "en": "✨ Distill"},
    "chat.distill_tip": {"zh": "提炼本轮对话记忆", "ja": "この会話から記憶を抽出", "en": "Distill memories from this session"},
    "chat.clear": {"zh": "清空", "ja": "消去", "en": "Clear"},
    "chat.clear_confirm": {"zh": "确认清空?", "ja": "本当に消去?", "en": "Confirm?"},
    "chat.close_tip": {"zh": "关闭聊天", "ja": "チャットを閉じる", "en": "Close Chat"},
    "chat.load_earlier": {"zh": "加载更早的记录", "ja": "過去の履歴を読み込む", "en": "Load Earlier Messages"},
    "chat.send": {"zh": "发送", "ja": "送信", "en": "Send"},
    "chat.offline_banner": {
        "zh": "离线陪伴中 · 本地互动与记录正常可用",
        "ja": "オフライン中 · タッチとローカル履歴は利用可能",
        "en": "Offline Mode · Local touch & history active",
    },
    "chat.configure_ai": {"zh": "配置 AI", "ja": "AI 設定", "en": "Setup AI"},
    "chat.distill_offline": {
        "zh": "离线陪伴模式暂不支持 AI 提炼，可用 /记住 手动记事哦～",
        "ja": "オフライン中は自動要約できません。/记住 で手動メモできますよ～",
        "en": "AI distillation is unavailable offline. Use /remember to save a note!",
    },
    "chat.remember_empty": {
        "zh": "在 /记住 后面加上想让我记住的内容吧～",
        "ja": "/记住 のあとに覚えてほしい内容を入力してね～",
        "en": "Add what you'd like me to remember after /remember~",
    },
    "chat.remember_saved": {
        "zh": "好哒，{name}已经认真记进小本本里啦！",
        "ja": "了解っ！{name}がしっかりメモ帳に書いたよ！",
        "en": "Got it! {name} carefully wrote that down!",
    },
    "chat.distill_empty": {
        "zh": "本轮还没有可提炼的对话，先聊聊吧～",
        "ja": "まだ要約できる会話がないみたい。少し話してみよう～",
        "en": "No messages to distill yet—let's chat first!",
    },
    "chat.distill_running": {
        "zh": "{name}正在提炼本轮精华…",
        "ja": "{name}が会話の要点をまとめています…",
        "en": "{name} is distilling key memories…",
    },
    "chat.distill_done": {
        "zh": "已提炼本轮精华写入长期记忆～",
        "ja": "要点を長期記憶に保存しました～",
        "en": "Saved distilled memories to long-term storage~",
    },
    "chat.distill_none": {
        "zh": "本轮没有需要新增的长期记忆～",
        "ja": "新しく追加する長期記憶はありませんでした～",
        "en": "No new long-term memories to add from this session~",
    },
    "chat.distill_failed": {
        "zh": "提炼失败，稍后再试试吧～",
        "ja": "要約に失敗しました。少し後でもう一度試してね～",
        "en": "Distillation failed—please try again later~",
    },

    # ── Config Center ──
    "center.window_title": {"zh": "桌宠配置中心", "ja": "デスクトップペット設定センター", "en": "Desktop Pet Config Center"},
    "center.sidebar_title": {"zh": "  配置中心", "ja": "  設定センター", "en": "  Settings"},
    "center.tab.ai": {"zh": "🧠  AI 与模型", "ja": "🧠  AI・モデル", "en": "🧠  AI & Models"},
    "center.tab.paths": {"zh": "🎭  角色与路径", "ja": "🎭  キャラ・言語", "en": "🎭  Pet & Paths"},
    "center.tab.memory": {"zh": "📚  记忆与同步", "ja": "📚  記憶と同期", "en": "📚  Memory & Sync"},
    "center.tab.health": {"zh": "🩺  环境体检与重置", "ja": "🩺  診断・リセット", "en": "🩺  Health & Reset"},
    "center.done": {"zh": "完成", "ja": "完了", "en": "Done"},
    "center.autosave": {"zh": "修改后自动保存到本机。", "ja": "変更は自動的にローカル保存されます。", "en": "Changes are saved locally automatically."},
    "center.saved": {"zh": "已保存在本机。", "ja": "ローカルに保存しました。", "en": "Saved locally."},
    "center.section_language": {"zh": "🌐 界面语言 / Language / 言語", "ja": "🌐 表示言語 / Language", "en": "🌐 Interface Language / 语言"},
    "center.language_hint": {
        "zh": "实时切换界面与离线互动语言（不影响你与 AI 的自由对话语言）。",
        "ja": "UI とオフライン反応の言語を即時切替（AI との会話言語には影響しません）。",
        "en": "Instantly switches UI & offline companion language (AI chats follow your own language).",
    },
    "center.section_characters": {"zh": "👥 角色切换与独立档案", "ja": "👥 キャラクター切替・独立プロファイル", "en": "👥 Characters & Isolated Profiles"},
    "center.characters_hint": {
        "zh": "每个角色各自保存专属 AI 后端、加密密钥、立绘、聊天记录、长期记忆与好感度，互不污染。",
        "ja": "各キャラごとに AI・暗号化キー・立ち絵・履歴・記憶・好感度が完全分離されます。",
        "en": "Each character keeps its own AI backend, encrypted key, artwork, chat history, memory & bond.",
    },
    "center.new_character": {"zh": "＋ 新建角色", "ja": "＋ 新規キャラ", "en": "＋ New Character"},
    "center.new_character_prompt": {"zh": "请输入新角色名称（如：小氖猫）", "ja": "新しいキャラクター名を入力してください", "en": "Enter a name for the new character"},
    "center.change_art": {"zh": "🖼️ 更换当前角色立绘", "ja": "🖼️ 立ち絵を変更", "en": "🖼️ Change Portrait"},
    "center.reset_art": {"zh": "↺ 恢复默认形象", "ja": "↺ 既定に戻す", "en": "↺ Default Look"},
    "center.section_backend": {"zh": "当前角色绑定的 AI 后端（切换后端不换角色）", "ja": "現在のキャラの AI バックエンド（キャラは維持）", "en": "AI Backend for Current Character (Keeps Character)"},
    "center.global_offline_title": {"zh": "☁️ 全局离线陪伴模式", "ja": "☁️ グローバル オフラインモード", "en": "☁️ Global Offline Companion Mode"},
    "center.global_offline_desc": {
        "zh": "开启后全程序保持离线（切换角色也不会自动连网，且保留各角色已保存的 AI 与密钥配置）。",
        "ja": "ONにするとキャラを切り替えてもオフラインを維持します（各キャラのAI設定は保持されます）。",
        "en": "Stays offline even when switching characters, while preserving every character's AI & key config.",
    },
    "center.global_offline_on": {"zh": "☁️ 已开启全局离线（点击恢复在线）", "ja": "☁️ オフライン中（クリックでオンライン復帰）", "en": "☁️ Offline Mode ON (Click to Go Online)"},
    "center.global_offline_off": {"zh": "🌐 当前允许在线（点击切为全局离线）", "ja": "🌐 オンライン許可中（クリックでオフライン）", "en": "🌐 Online Allowed (Click for Offline Mode)"},
    "center.offline_title": {"zh": "离线陪伴模式 · 开箱即用", "ja": "オフラインお供モード · 設定不要", "en": "Offline Companion Mode · Ready to Play"},
    "center.offline_desc": {
        "zh": "无需安装 Codex CLI，也无需填写任何 API Key。你可以正常使用 7 区域触摸互动、好感度升级解锁台词、本地预设陪聊、/记住 手动记事，以及此前缓存的本地数据。",
        "ja": "Codex CLI や API Key なしですぐ遊べます。7エリアのタッチ反応、好感度レベルアップ台詞、ローカルおしゃべり、/记住 メモ、保存済みキャッシュがそのまま使えます。",
        "en": "No Codex CLI or API key needed. Enjoy 7-zone touch reactions, affinity-tiered replies, local chat, /remember notes, and any cached replies right away.",
    },
    "center.offline_tip": {
        "zh": "桌宠右上角会显示柔和的「离线中」小徽章，随时点它即可回来接入 AI。",
        "ja": "右上に小さな「オフライン」バッジが表示されます。クリックすればいつでも AI 設定に戻れます。",
        "en": "A cute 'Offline' badge appears at the top-right—click it anytime to connect an AI.",
    },
    "backend.codex_cli": {"zh": "ChatGPT (Codex CLI)", "ja": "ChatGPT (Codex CLI)", "en": "ChatGPT (Codex CLI)"},
    "backend.offline": {"zh": "离线陪伴模式", "ja": "オフラインモード", "en": "Offline Mode"},
    "backend.gemini": {"zh": "Gemini", "ja": "Gemini", "en": "Gemini"},
    "backend.deepseek": {"zh": "DeepSeek", "ja": "DeepSeek", "en": "DeepSeek"},
    "backend.claude": {"zh": "Claude", "ja": "Claude", "en": "Claude"},
    "backend.openai": {"zh": "OpenAI API", "ja": "OpenAI API", "en": "OpenAI API"},
    "provider_hint.codex_cli": {
        "zh": "使用本机已登录的 Codex 回复和提炼记忆，消耗本机订阅额度。",
        "ja": "ローカルでログイン済みの Codex CLI を使って会話・記憶抽出を行います。",
        "en": "Uses your locally signed-in Codex CLI for replies and memory distillation.",
    },
    "provider_hint.offline": {
        "zh": "纯本地桌宠模式，无需任何 AI 终端或 API；保留触摸互动、好感度养成与本地聊天记录。",
        "ja": "完全ローカル動作。AI なしでタッチ・好感度・チャット履歴を楽しめます。",
        "en": "Pure local pet mode with zero AI required—keeps touch, affinity, and local history.",
    },
    "provider_hint.gemini": {
        "zh": "在线 API：直连 Google Gemini API，支持自定义 Base URL 与模型。",
        "ja": "オンライン API：Google Gemini API に直接接続します。",
        "en": "Online API: connects directly to Google Gemini API.",
    },
    "provider_hint.deepseek": {
        "zh": "在线 API：直连 DeepSeek API，默认使用 deepseek-chat，性价比高。",
        "ja": "オンライン API：DeepSeek API に接続します（既定: deepseek-chat）。",
        "en": "Online API: connects to DeepSeek API (default: deepseek-chat).",
    },
    "provider_hint.claude": {
        "zh": "在线 API：直连 Anthropic Claude Messages API，擅长细腻对话与写作。",
        "ja": "オンライン API：Anthropic Claude API に接続します。",
        "en": "Online API: connects to Anthropic Claude Messages API.",
    },
    "provider_hint.openai": {
        "zh": "在线 API：兼容 OpenAI 及所有兼容接口（含中转站、硅基流动、本地 Ollama）。",
        "ja": "オンライン API：OpenAI および互換 API（ローカル Ollama 等）に対応。",
        "en": "Online API: supports OpenAI & any compatible endpoint (including local Ollama).",
    },

    # ── Pet Window Notices ──
    "pet.triple_pat": {
        "zh": "连摸三下啦，{name}好开心！",
        "ja": "3回もなでてくれた！{name}とっても嬉しいよ！",
        "en": "Three pats in a row! {name} is super happy!",
    },
    "pet.pat_busy": {
        "zh": "嘿嘿，{name}收到你的摸摸啦～",
        "ja": "えへへ、{name}ちゃんと受け取ったよ～",
        "en": "Hehe, {name} felt your head pat~",
    },
    "pet.thinking": {"zh": "嗯…让我反应一下~", "ja": "んー…ちょっと待っててね～", "en": "Hmm… let me think~"},
    "pet.reserved_notice": {
        "zh": "接口还在准备中，可以先填写配置～",
        "ja": "このAPIは準備中ですが、設定だけ先に保存できますよ～",
        "en": "This backend is coming soon—you can save its settings now~",
    },
    "pet.save_failed": {
        "zh": "设置没有保存成功，请检查文件和权限。",
        "ja": "設定を保存できませんでした。ファイル権限を確認してください。",
        "en": "Could not save settings. Please check file permissions.",
    },
    "pet.health_ok": {"zh": "环境检查通过", "ja": "環境チェック完了（問題なし）", "en": "All checks passed"},
    "pet.health_issues": {
        "zh": "有 {count} 项需要查看",
        "ja": "{count} 件の確認事項があります",
        "en": "{count} item(s) to review",
    },
    "pet.health_fix": {"zh": "去设置", "ja": "設定へ", "en": "Configure"},
    "pet.reset_button": {"zh": "↺ 一键恢复出厂默认配置", "ja": "↺ 初期設定にリセット", "en": "↺ Reset to Factory Defaults"},
    "pet.reset_confirm": {
        "zh": "再点一次确认恢复默认配置",
        "ja": "もう一度クリックしてリセットを確定",
        "en": "Click again to confirm reset",
    },

    # ── Config Center Detailed Sections ──
    "center.footer": {"zh": "桌面陪伴  ·  V5", "ja": "デスクトップお供  ·  V5", "en": "Desktop Pet  ·  V5"},
    "center.codex_path_title": {"zh": "Codex 程序路径", "ja": "Codex CLI パス", "en": "Codex CLI Path"},
    "center.codex_path_desc": {
        "zh": "留空会在每台电脑上自动查找，也可以指定 codex.exe。",
        "ja": "空欄の場合は自動検出されます。codex.exe を直接指定することもできます。",
        "en": "Leave blank to auto-detect on each PC, or select codex.exe manually.",
    },
    "center.codex_path_ph": {"zh": "自动查找 codex.exe", "ja": "codex.exe を自動検出", "en": "Auto-detect codex.exe"},
    "center.detect": {"zh": "🔍 自动检测", "ja": "🔍 自動検出", "en": "🔍 Auto-Detect"},
    "center.browse_ellipsis": {"zh": "📂 浏览…", "ja": "📂 参照…", "en": "📂 Browse…"},
    "center.badge_found": {"zh": "✅ 已检测到 {name}", "ja": "✅ {name} を検出しました", "en": "✅ Found {name}"},
    "center.badge_missing": {"zh": "⚠️ 未检测到，可点浏览指定", "ja": "⚠️ 見つかりません（参照で指定可）", "en": "⚠️ Not found — click Browse to locate"},
    "center.codex_model_title": {"zh": "Codex 模型", "ja": "Codex モデル", "en": "Codex Model"},
    "center.codex_model_desc": {
        "zh": "轻快适合闲聊，高配适合复杂任务。跟随默认会使用本机设置。",
        "ja": "軽快モデルは雑談向け、上位モデルは複雑な作業向けです。",
        "en": "Fast models suit casual chat; higher tiers handle complex tasks.",
    },
    "model.default": {"zh": "跟随本机默认", "ja": "ローカル既定に従う", "en": "Follow Local Default"},
    "model.gpt-6-luna": {"zh": "6-luna 轻快", "ja": "6-luna 軽快", "en": "6-luna Fast"},
    "model.gpt-6.2-sol": {"zh": "6.2-sol 均衡", "ja": "6.2-sol バランス", "en": "6.2-sol Balanced"},
    "model.gpt-6.3-astra": {"zh": "6.3-astra 高配", "ja": "6.3-astra 高性能", "en": "6.3-astra Pro"},
    "center.reasoning_title": {"zh": "思考深度", "ja": "思考の深さ", "en": "Reasoning Effort"},
    "center.reasoning_desc": {
        "zh": "快速更快给出回复，标准会多花一点时间思考。",
        "ja": "「低」は応答が速く、「標準」はじっくり考えて返答します。",
        "en": "Low replies faster; Medium spends more time thinking.",
    },
    "effort.default": {"zh": "跟随默认", "ja": "既定に従う", "en": "Default"},
    "effort.low": {"zh": "快速 low", "ja": "高速 low", "en": "Fast (low)"},
    "effort.medium": {"zh": "标准 medium", "ja": "標準 medium", "en": "Standard (medium)"},
    "center.quota_title": {"zh": "本机订阅额度", "ja": "ローカル利用枠", "en": "Local Subscription Quota"},
    "center.quota_refresh": {"zh": "↻ 刷新额度", "ja": "↻ 更新", "en": "↻ Refresh"},
    "center.quota_desc": {
        "zh": "从本机最近的 Codex 会话读取剩余额度，登录并使用后才有数据。",
        "ja": "最近の Codex セッションから残り枠を読み取ります（ログイン後に表示）。",
        "en": "Reads remaining quota from recent local Codex sessions after sign-in.",
    },
    "center.quota_none": {"zh": "{period} 暂无数据", "ja": "{period} データなし", "en": "{period} No data"},
    "center.quota_left": {"zh": "{period} 剩余 {pct}%   ·   {reset}", "ja": "{period} 残り {pct}%   ·   {reset}", "en": "{period} {pct}% left   ·   {reset}"},
    "center.api_title": {"zh": "在线 API 配置（与本地 CLI 独立）", "ja": "オンライン API 設定（CLI と独立）", "en": "Online API Settings (Separate from CLI)"},
    "center.api_desc": {
        "zh": "Base URL 与模型名称留空时自动使用所选服务商默认值；本地 Ollama 可填 http://127.0.0.1:11434/v1 免填密钥。",
        "ja": "URL・モデル名が空欄の場合は既定値を使用します。ローカル Ollama はキー不要で接続できます。",
        "en": "Leave URL/Model blank to use provider defaults. Local Ollama (127.0.0.1:11434/v1) needs no key.",
    },
    "center.api_test": {"zh": "⚡ 测试连接", "ja": "⚡ 接続テスト", "en": "⚡ Test Connection"},
    "center.api_testing": {"zh": "正在测试连接…", "ja": "接続テスト中…", "en": "Testing connection…"},
    "center.api_activate": {"zh": "✅ 启用 {name}", "ja": "✅ {name} を有効化", "en": "✅ Use {name}"},
    "center.api_base_url": {"zh": "API 地址（Base URL）", "ja": "API URL (Base URL)", "en": "API Base URL"},
    "center.api_base_url_ph": {"zh": "服务商提供的接口地址", "ja": "プロバイダーのエンドポイント URL", "en": "Provider endpoint URL"},
    "center.api_key": {"zh": "API Key（密钥）", "ja": "API キー", "en": "API Key"},
    "center.api_key_ph": {"zh": "服务商提供的个人密钥", "ja": "個人の API キー", "en": "Your personal API key"},
    "center.api_model": {"zh": "模型名称", "ja": "モデル名", "en": "Model Name"},
    "center.api_model_ph": {"zh": "填写服务商列出的模型编号", "ja": "使用するモデル ID を入力", "en": "Model identifier from provider"},
    "center.api_security": {
        "zh": "密钥通过 Windows DPAPI 加密保存（仅当前系统账户可解密），绝不以明文写入配置文件。",
        "ja": "APIキーは Windows DPAPI で暗号化保存され、平文では保存されません。",
        "en": "API keys are encrypted with Windows DPAPI (current user only) and never stored in plaintext.",
    },
    "center.display_name_title": {"zh": "角色显示名称", "ja": "キャラクター表示名", "en": "Display Name"},
    "center.display_name_ph": {"zh": "显示在桌宠和聊天窗口的名字", "ja": "デスクトップやチャットに表示される名前", "en": "Name shown on the pet and chat window"},
    "center.persona_title": {"zh": "人格设定（Prompt）", "ja": "性格・口調プロンプト", "en": "Persona Prompt"},
    "center.persona_restore": {"zh": "↺ 恢复默认人格", "ja": "↺ 既定に戻す", "en": "↺ Restore Default"},
    "center.persona_desc": {
        "zh": "告诉助手怎么称呼你、用什么语气说话。清空后使用角色默认设定。",
        "ja": "呼び方や口調を指定できます。空欄にすると既定の性格が使われます。",
        "en": "Tell the assistant how to address you and speak. Clear to use default persona.",
    },
    "center.paths_intro": {
        "zh": "路径从桌宠文件夹开始计算。选择内置文件夹后，整包搬家仍能找到它。",
        "ja": "相対パスはアプリフォルダ基準です。そのまま別PCへコピーしても動作します。",
        "en": "Relative paths resolve from the app folder so the portable package moves cleanly.",
    },
    "path.art_dir.title": {"zh": "立绘与素材目录", "ja": "立ち絵・素材フォルダ", "en": "Artwork Directory"},
    "path.art_dir.hint": {"zh": "存放立绘原图和各角色的动作文件夹。", "ja": "立ち絵画像やモーション素材を保存します。", "en": "Stores character portraits and motion assets."},
    "path.live2d_dist_dir.title": {"zh": "Live2D 渲染包目录", "ja": "Live2D 描画パッケージ", "en": "Live2D Dist Directory"},
    "path.live2d_dist_dir.hint": {"zh": "请选择包含 index.html 和 characters 的 dist 文件夹。", "ja": "index.html と characters を含む dist フォルダを指定してください。", "en": "Select the dist folder containing index.html and characters."},
    "path.history_dir.title": {"zh": "聊天记录目录", "ja": "チャット履歴フォルダ", "en": "Chat History Directory"},
    "path.history_dir.hint": {"zh": "保存对话。换目录后，原记录仍在旧位置。", "ja": "会話ログを保存します。変更しても旧ログはそのまま残ります。", "en": "Stores chat logs. Changing this keeps previous logs intact."},
    "path.memory_dir.title": {"zh": "长期记忆目录", "ja": "長期記憶フォルダ", "en": "Long-Term Memory Directory"},
    "path.memory_dir.hint": {"zh": "保存笔记、导入的记忆和本地快照。", "ja": "メモ・インポート記憶・ローカルスナップショットを保存します。", "en": "Stores notes, imported memories, and local snapshots."},
    "path.state_dir.title": {"zh": "陪伴状态目录", "ja": "お供ステータスフォルダ", "en": "Companion State Directory"},
    "path.state_dir.hint": {"zh": "保存摸头次数、亲密度和初次见面日期。", "ja": "なで回数・好感度・初めて会った日を保存します。", "en": "Stores pat counts, affinity level, and first-met date."},
    "path.antigravity_memory_path.title": {"zh": "外部共享记忆文件", "ja": "外部共有記憶ファイル", "en": "External Shared Memory File"},
    "path.antigravity_memory_path.hint": {"zh": "可选。文件内容会作为 AI 回复的背景，留空可停用。", "ja": "任意。AI応答の背景知識として読み込みます（空欄で無効）。", "en": "Optional. Loaded as extra AI background context; leave blank to disable."},
    "center.btn_default": {"zh": "↺ 默认", "ja": "↺ 既定", "en": "↺ Default"},
    "center.btn_browse": {"zh": "📂 浏览", "ja": "📂 参照", "en": "📂 Browse"},
    "center.btn_open": {"zh": "📁 打开", "ja": "📁 開く", "en": "📁 Open"},
    "memory.sync_btn": {"zh": "↻ 同步本地记忆", "ja": "↻ ローカル記憶を同期", "en": "↻ Sync Local Memory"},
    "memory.sync_hint": {"zh": "读取本机 Codex 记忆并更新快照，不会修改原文件。", "ja": "ローカルの Codex 記憶を読み取りスナップショットを更新します（元ファイルは変更しません）。", "en": "Reads local Codex memory and updates the snapshot without editing source files."},
    "memory.import_btn": {"zh": "📋 导入云端记忆", "ja": "📋 クラウド記憶をインポート", "en": "📋 Import Cloud Memory"},
    "memory.import_hint": {"zh": "先备份旧记忆，再导入剪贴板中的文字，剪贴板为空时可选文件。", "ja": "旧データをバックアップ後、クリップボードまたはファイルから取り込みます。", "en": "Backs up old memory, then imports from clipboard (or a file if clipboard is empty)."},
    "memory.export_btn": {"zh": "📤 导出给网页版", "ja": "📤 Web版へエクスポート", "en": "📤 Export for Web AI"},
    "memory.export_hint": {"zh": "将记忆和笔记复制到剪贴板，请先检查隐私再自行粘贴到网页。", "ja": "記憶とメモをクリップボードにコピーします。プライバシーを確認して貼り付けてください。", "en": "Copies memory & notes to clipboard. Review privacy before pasting to web apps."},
    "memory.web_btn": {"zh": "🌐 打开 ChatGPT 网页记忆页", "ja": "🌐 ChatGPT 記憶設定ページを開く", "en": "🌐 Open ChatGPT Memory Page"},
    "memory.web_hint": {"zh": "在默认浏览器里查看或管理 ChatGPT 保存的记忆。", "ja": "ブラウザで ChatGPT のパーソナライズ記憶ページを開きます。", "en": "Opens ChatGPT's Personalization Memory settings in your default browser."},
    "memory.folder_btn": {"zh": "📂 打开记忆目录", "ja": "📂 記憶フォルダを開く", "en": "📂 Open Memory Folder"},
    "memory.folder_hint": {"zh": "在文件管理器中查看笔记、快照和备份。", "ja": "エクスプローラーでメモ・スナップショット・バックアップを確認します。", "en": "Opens the local folder containing notes, snapshots, and backups."},
    "center.recheck": {"zh": "🔍 重新体检", "ja": "🔍 再チェック", "en": "🔍 Re-check"},
    "center.migration_title": {"zh": "如何迁移到其他电脑", "ja": "別PCへの移行方法", "en": "How to Migrate to Another PC"},
    "center.migration_desc": {
        "zh": "退出桌宠，清空密钥，复制整个文件夹。在新电脑上双击 {launcher}。外部路径和开机自启需重新指定。",
        "ja": "アプリを終了してAPIキーを消去し、フォルダごとコピーします。新しいPCで {launcher} を起動してください。",
        "en": "Quit the pet, clear API keys, and copy the whole folder. Launch {launcher} on the new PC.",
    },
    "center.migration_privacy": {
        "zh": "分享给别人前，请移除私人聊天、记忆、陪伴数据和个人配置。",
        "ja": "他人に共有する前に、チャット履歴・記憶・お供データ・個人設定を削除してください。",
        "en": "Before sharing with others, remove private chats, memories, state data, and personal config.",
    },
    "center.reset_hint": {
        "zh": "恢复默认会清空密钥和自定义配置，保留聊天、记忆和陪伴数据。",
        "ja": "リセットするとAPIキーとカスタム設定は初期化されますが、チャットや記憶は保持されます。",
        "en": "Reset clears keys and custom settings while keeping chats, memories, and bond data.",
    },

    # ── Health Check Items ──
    "health.art.label": {"zh": "立绘原图", "ja": "立ち絵画像", "en": "Portrait Artwork"},
    "health.art.ok": {"zh": "可以读取 {name}。", "ja": "{name} を読み込み可能です。", "en": "Readable: {name}."},
    "health.art.err": {"zh": "请选择包含 {name} 的素材目录。", "ja": "{name} を含む素材フォルダを選択してください。", "en": "Please select an artwork folder containing {name}."},
    "health.live2d.label": {"zh": "Live2D 离线渲染引擎", "ja": "Live2D 描画エンジン", "en": "Live2D Engine"},
    "health.live2d.ok": {"zh": "已找到网页入口和角色模型。", "ja": "Webエントリとモデルを検出しました。", "en": "Web entry and character model found."},
    "health.live2d.err": {"zh": "请选择含 index.html 和角色 rig.json 的 dist 文件夹。", "ja": "index.html と rig.json を含む dist フォルダを選択してください。", "en": "Select the dist folder with index.html and rig.json."},
    "health.ai.label": {"zh": "AI 后端", "ja": "AI バックエンド", "en": "AI Backend"},
    "health.ai.offline": {"zh": "已开启纯离线陪伴模式，触摸、好感度与本地记录均正常可用。", "ja": "オフラインお供モードが有効です（タッチ・好感度・履歴利用可）。", "en": "Offline companion mode enabled (touch, bond & local history active)."},
    "health.ai.codex_ok": {"zh": "已找到 Codex 程序，请确保本机已登录。", "ja": "Codex CLI を検出しました（ログイン済みか確認してください）。", "en": "Codex CLI found. Make sure you are signed in locally."},
    "health.ai.codex_warn": {
        "zh": "未找到 codex.exe，当前自动使用离线陪伴模式；如需 AI 对话可自动检测或浏览选择。",
        "ja": "codex.exe が見つからないためオフラインモード中。AI会話には検出または参照で指定してください。",
        "en": "codex.exe not found; using offline companion mode. Auto-detect or browse to enable AI.",
    },
    "health.ai.api_ok": {
        "zh": "已配置在线 API（{provider} · {model}），密钥已加密保存。",
        "ja": "オンライン API 設定済み（{provider} · {model}）、キーは暗号化保存されています。",
        "en": "Online API configured ({provider} · {model}); key stored encrypted.",
    },
    "health.ai.api_missing": {
        "zh": "所选在线 API（{provider}）尚未填写密钥，当前自动使用离线陪伴模式；填入密钥后立即生效。",
        "ja": "{provider} の API キーが未入力のためオフラインモード中。入力するとすぐ有効になります。",
        "en": "API key missing for {provider}; using offline mode until a key is entered.",
    },
    "health.history_dir.label": {"zh": "聊天记录", "ja": "チャット履歴", "en": "Chat History"},
    "health.memory_dir.label": {"zh": "长期记忆", "ja": "長期記憶", "en": "Long-Term Memory"},
    "health.state_dir.label": {"zh": "陪伴状态", "ja": "お供ステータス", "en": "Companion State"},
    "health.dir.ok": {"zh": "目录可以读写。", "ja": "読み書き可能です。", "en": "Directory is readable and writable."},
    "health.dir.err": {"zh": "读写失败，请选择有写入权限的文件夹。", "ja": "読み書き失敗。書き込み権限のあるフォルダを指定してください。", "en": "Read/write failed. Please choose a writable folder."},
    "health.external.label": {"zh": "外部共享记忆", "ja": "外部共有記憶", "en": "External Memory"},
    "health.external.ok": {"zh": "文件可以读取。", "ja": "読み込み可能です。", "en": "File is readable."},
    "health.external.err": {"zh": "文件不可读，可重新选择或清空。", "ja": "読み込めません。再選択するか空欄にしてください。", "en": "File unreadable; re-select or clear."},
}

POKES_BY_LANG: dict[str, tuple[str, ...]] = {
    "zh": ("嘿，今天过得怎么样？", "找{name}有事吗？", "我在，咱们聊聊吧！"),
    "ja": ("ねぇ、今日はどんな調子？", "{name}に何か用かな？", "ここにいるよ、おしゃべりしよ！"),
    "en": ("Hey, how's your day going?", "Need {name} for something?", "I'm right here—let's hang out!"),
}

REMINDERS_BY_LANG: dict[str, tuple[str, ...]] = {
    "zh": ("坐了一会儿啦，起来喝口水吧～", "{name}提醒你，伸个懒腰，看看远处吧。"),
    "ja": ("そろそろ一息入れて、お水を飲もうよ～", "{name}からのお知らせ！伸びをして遠くを見てね。"),
    "en": ("You've been sitting for a while—time for a sip of water~", "{name} says: stretch a little and rest your eyes!"),
}


def normalize_lang(lang: str | None) -> str:
    code = (lang or "zh").strip().lower()
    if code.startswith("ja") or code == "jp":
        return "ja"
    if code.startswith("en"):
        return "en"
    return "zh"


def tr(key: str, lang: str = "zh", **kwargs: object) -> str:
    table = _STRINGS.get(key)
    if table is None:
        return key
    code = normalize_lang(lang)
    template = table.get(code) or table.get("zh") or key
    return template.format(**kwargs) if kwargs else template
