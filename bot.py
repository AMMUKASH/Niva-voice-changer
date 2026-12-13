import asyncio
import json
import os
import subprocess
from aiohttp import web
from telethon import Button, TelegramClient, events
from telethon.errors import SessionPasswordNeededError
from telethon.sessions import StringSession
from telethon.tl.types import User

import config
from vc_manager import vc_manager

os.makedirs(config.TEMP_AUDIO_DIR, exist_ok=True)


def load_json(path: str, default: dict) -> dict:
    if not os.path.exists(path):
        return dict(default)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else dict(default)
    except Exception:
        return dict(default)


def save_json(path: str, data: dict) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def get_user_cfg(uid: int) -> dict:
    settings = load_json(config.SETTINGS_FILE, {})
    cfg = settings.get(str(uid), {})
    return cfg if isinstance(cfg, dict) else {}


def update_user_cfg(uid: int, key: str, value) -> None:
    settings = load_json(config.SETTINGS_FILE, {})
    ukey = str(uid)
    if ukey not in settings or not isinstance(settings[ukey], dict):
        settings[ukey] = {}
    settings[ukey][key] = value
    save_json(config.SETTINGS_FILE, settings)


def is_voice_enabled(uid: int) -> bool:
    return bool(get_user_cfg(uid).get("voice_enabled", True))


def set_voice_enabled(uid: int, enabled: bool) -> None:
    update_user_cfg(uid, "voice_enabled", enabled)


def get_user_preset(uid: int) -> str:
    preset = get_user_cfg(uid).get("preset", config.DEFAULT_PRESET)
    return preset if preset in config.VOICE_PRESETS else config.DEFAULT_PRESET


def set_user_preset(uid: int, preset_name: str) -> bool:
    if preset_name not in config.VOICE_PRESETS:
        return False
    update_user_cfg(uid, "preset", preset_name)
    return True


def get_user_volume(uid: int) -> int:
    raw = get_user_cfg(uid).get("volume_level", config.DEFAULT_VOLUME_LEVEL)
    try:
        val = int(raw)
    except Exception:
        val = config.DEFAULT_VOLUME_LEVEL
    return max(config.MIN_VOLUME, min(config.MAX_VOLUME, val))


def set_user_volume(uid: int, level: int) -> int:
    clamped = max(config.MIN_VOLUME, min(config.MAX_VOLUME, int(level)))
    update_user_cfg(uid, "volume_level", clamped)
    return clamped


def apply_voice_preset(
    input_path: str,
    output_path: str,
    preset_name: str = config.DEFAULT_PRESET,
    output_format: str | None = None,
    volume_level: int | None = None,
) -> None:
    preset = config.VOICE_PRESETS.get(preset_name) or config.VOICE_PRESETS[config.DEFAULT_PRESET]
    pitch = float(preset["pitch"])
    preset_vol = float(preset["volume"])
    highpass = int(preset["highpass"])
    lowpass = int(preset["lowpass"])
    bass_gain = float(preset.get("bass_gain", 5.0))
    use_echo = bool(preset.get("echo", False))

    level = config.DEFAULT_VOLUME_LEVEL if volume_level is None else max(
        config.MIN_VOLUME, min(config.MAX_VOLUME, int(volume_level))
    )
    # 100 = 1.0x, 600 = 6.0x, 1000 = 10.0x
    user_mult = level / 100.0
    final_vol = round(preset_vol * user_mult, 3)

    shifted_rate = int(config.SAMPLE_RATE * pitch)
    tempo = max(0.5, min(2.0, 1.0 / pitch)) if pitch > 0 else 1.0

    filters = [
        f"asetrate={shifted_rate}",
        f"aresample={config.SAMPLE_RATE}",
        f"atempo={tempo:.4f}",
        f"highpass=f={highpass}",
        f"equalizer=f=180:width_type=o:width=1.2:g={bass_gain}",
        f"lowpass=f={lowpass}",
        "acompressor=threshold=-16dB:ratio=4:attack=10:release=100",
        f"volume={final_vol}",
        "alimiter=limit=0.98:attack=5:release=50",
    ]
    if use_echo:
        filters.append("aecho=0.8:0.7:35:0.15")

    filter_chain = ",".join(filters)

    cmd = ["ffmpeg", "-y", "-i", input_path, "-af", filter_chain]
    if output_format == "mp3":
        cmd.extend(["-f", "mp3"])
    else:
        cmd.extend(["-c:a", "libopus", "-b:a", "64k"])
    cmd.append(output_path)

    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        err_tail = (proc.stderr or "").strip().splitlines()[-3:]
        raise RuntimeError(" | ".join(err_tail) if err_tail else "ffmpeg failed")


START_CAPTION = (
    "🎙️ **ɴᴏᴠᴀ ᴠᴏɪᴄᴇ ʙᴏᴛ**\n\n"
    "> ✨ ꜰᴜʟʟ ʟᴏᴜᴅ + ʀᴇᴀʟ ʙʜᴀʀɪ ᴅꜱᴘ ᴘʀᴇꜱᴇᴛꜱ\n"
    "> 🔊 ᴠᴏʟᴜᴍᴇ ᴄᴏɴᴛʀᴏʟ (`0 - 1000`)\n"
    "> 🔐 ᴀᴄᴄᴏᴜɴᴛ ʟᴏɢɪɴ & ᴠᴄ ꜱᴛʀᴇᴀᴍ\n\n"
    f"👑 **ᴏᴡɴᴇʀ:** {config.OWNER_USERNAME}\n"
    f"📢 **ᴜᴘᴅᴀᴛᴇ:** [ᴄʟɪᴄᴋ ʜᴇʀᴇ]({config.UPDATE_CHANNEL})\n"
    f"💬 **ꜱᴜᴘᴘᴏʀᴛ:** [ᴄʟɪᴄᴋ ʜᴇʀᴇ]({config.SUPPORT_CHAT})"
)

HELP_MENU_TEXT = (
    "📜 **ʜᴇʟᴘ ᴍᴇɴᴜ**\n\n"
    "> 🔹 `/start` — ꜱᴛᴀʀᴛ ᴍᴇɴᴜ & ʙᴏᴛ ɪɴꜰᴏ\n"
    "> 🔹 `/help` — ᴀʟʟ ᴄᴏᴍᴍᴀɴᴅꜱ ʟɪꜱᴛ\n"
    "> 🔹 `/guide` — ᴄᴏᴍᴘʟᴇᴛᴇ ᴜꜱᴀɢᴇ ɢᴜɪᴅᴇ\n"
    "> 🔹 `/preset` — 3 ᴠᴏɪᴄᴇ ᴘʀᴇꜱᴇᴛꜱ ᴄʜᴜɴᴇɪɴ\n"
    "> 🔹 `/volume <0-1000>` — ᴠᴏʟᴜᴍᴇ ᴀᴅᴊᴜꜱᴛ ᴋᴀʀᴇɪɴ\n"
    "> 🔹 `/voiceon` — ᴠᴏɪᴄᴇ ᴄʜᴀɴɢᴇʀ ᴏɴ ᴋᴀʀᴇɪɴ\n"
    "> 🔹 `/voiceoff` — ᴠᴏɪᴄᴇ ᴄʜᴀɴɢᴇʀ ᴏꜰꜰ ᴋᴀʀᴇɪɴ\n"
    "> 🔹 `/login` — ᴀᴄᴄᴏᴜɴᴛ ʟᴏɢɪɴ ꜱᴛᴀʀᴛ ᴋᴀʀᴇɪɴ\n"
    "> 🔹 `/accounts` — ʟᴏɢɢᴇᴅ-ɪɴ ᴀᴄᴄᴏᴜɴᴛꜱ ᴅᴇᴋʜᴇɪɴ\n"
    "> 🔹 `/status` — ᴀᴘɴᴀ ꜱᴛᴀᴛᴜꜱ ᴄʜᴇᴄᴋ ᴋᴀʀᴇɪɴ\n"
    "> 🔹 `/logout` — ᴀᴘɴᴀ ꜱᴇꜱꜱɪᴏɴ ʜᴀᴛᴀʏᴇɪɴ\n"
    "> 🔹 `/joinvc <chat_id>` — ᴠᴄ ᴍᴇɪɴ ᴀᴜᴅɪᴏ ꜱᴛʀᴇᴀᴍ ᴋᴀʀᴇɪɴ\n"
    "> 🔹 `/leavevc <chat_id>` — ᴠᴄ ꜱᴇ ʟᴇᴀᴠᴇ ᴋᴀʀᴇɪɴ"
)

GUIDE_TEXT = (
    "📘 **ᴄᴏᴍᴘʟᴇᴛᴇ ɢᴜɪᴅᴇ**\n\n"
    "> 1️⃣ **ᴠᴏɪᴄᴇ ɴᴏᴛᴇ ʙʜᴇᴊᴇɪɴ:** ᴠᴏɪᴄᴇ ᴄʜᴀɴɢᴇʀ **ᴏɴ** ʜᴏɴᴇ ᴘᴀʀ ᴠᴏɪᴄᴇ ɴᴏᴛᴇ ᴀᴘᴋᴇ ꜱᴇʟᴇᴄᴛᴇᴅ ᴘʀᴇꜱᴇᴛ + ᴠᴏʟᴜᴍᴇ ꜱᴇ ᴘʀᴏᴄᴇꜱꜱ ʜᴏɢᴀ.\n"
    "> 2️⃣ **ᴠᴏʟᴜᴍᴇ (`0 - 1000`):** `/volume 1000` ʏᴀ ʙᴜᴛᴛᴏɴꜱ ꜱᴇ ᴠᴏʟᴜᴍᴇ ꜱᴇᴛ ᴋᴀʀᴇɪɴ (`100` = 1x, `1000` = 10x).\n"
    "> 3️⃣ **3 ᴘʀᴇꜱᴇᴛꜱ:** `/preset deep_loud`, `/preset warm_clear`, ʏᴀ `/preset soft_deep`.\n"
    "> 4️⃣ **ᴀᴄᴄᴏᴜɴᴛ ʟᴏɢɪɴ:** `/login` → ᴘʜᴏɴᴇ → ᴏᴛᴘ → (2ꜰᴀ). `/accounts` ꜱᴇ ʟɪꜱᴛ ᴅᴇᴋʜᴇɪɴ.\n"
    "> 5️⃣ **ᴠᴄ ꜱᴛʀᴇᴀᴍ:** ᴀᴜᴅɪᴏ ᴘᴀʀ ʀᴇᴘʟʏ ᴋᴀʀᴋᴇ `/joinvc -1001234567890` ʙʜᴇᴊᴇɪɴ; ʀᴏᴋɴᴇ ᴋᴇ ʟɪʏᴇ `/leavevc -1001234567890`."
)


def main_buttons():
    return [
        [
            Button.inline("📜 ʜᴇʟᴘ ᴍᴇɴᴜ", data=b"menu_help"),
            Button.inline("📘 ɢᴜɪᴅᴇ", data=b"menu_guide"),
        ],
        [
            Button.inline("🎛️ ᴘʀᴇꜱᴇᴛꜱ", data=b"menu_presets"),
            Button.inline("🔊 ᴠᴏʟᴜᴍᴇ (0-1000)", data=b"menu_volume"),
        ],
        [
            Button.inline("👥 ᴀᴄᴄᴏᴜɴᴛꜱ", data=b"show_accounts"),
            Button.inline("🔐 ʟᴏɢɪɴ", data=b"start_login"),
        ],
        [
            Button.inline("🎙️ ᴠᴏɪᴄᴇ ᴏɴ", data=b"voice_on"),
            Button.inline("🔇 ᴠᴏɪᴄᴇ ᴏꜰꜰ", data=b"voice_off"),
        ],
        [
            Button.url("📢 ᴜᴘᴅᴀᴛᴇ", config.UPDATE_CHANNEL),
            Button.url("💬 ꜱᴜᴘᴘᴏʀᴛ", config.SUPPORT_CHAT),
        ],
    ]


def preset_buttons():
    return [
        [
            Button.inline("ʀᴇᴀʟ ʙʜᴀʀɪ", data=b"set_preset:deep_loud"),
            Button.inline("ᴄʟᴇᴀʀ ʙᴀʀɪᴛᴏɴᴇ", data=b"set_preset:warm_clear"),
        ],
        [
            Button.inline("ʜᴇᴀᴠʏ ᴄʜᴇꜱᴛ", data=b"set_preset:soft_deep"),
        ],
    ]


def volume_buttons(current_vol: int):
    return [
        [
            Button.inline("🔇 0", data=b"set_vol:0"),
            Button.inline("100", data=b"set_vol:100"),
            Button.inline("300", data=b"set_vol:300"),
        ],
        [
            Button.inline("600", data=b"set_vol:600"),
            Button.inline("850", data=b"set_vol:850"),
            Button.inline("🔥 1000", data=b"set_vol:1000"),
        ],
        [
            Button.inline("➖ -100", data=f"step_vol:{max(0, current_vol - 100)}".encode()),
            Button.inline("➕ +100", data=f"step_vol:{min(1000, current_vol + 100)}".encode()),
        ],
    ]


bot = TelegramClient("nova_voice_bot_runner", config.API_ID, config.API_HASH)
login_states: dict[int, dict] = {}


def format_presets_text(uid: int) -> str:
    current = get_user_preset(uid)
    vol = get_user_volume(uid)
    lines = [f"🎛️ **3 ᴠᴏɪᴄᴇ ᴘʀᴇꜱᴇᴛꜱ** (ᴀᴄᴛɪᴠᴇ: `{current}` | ᴠᴏʟ: `{vol}/1000`)\n"]
    for name, cfg in config.VOICE_PRESETS.items():
        mark = "✅ " if name == current else ""
        lines.append(
            f"> {mark}`{name}` — **{cfg['label']}** (`{cfg['pitch']}x` ᴘɪᴛᴄʜ, `{cfg['volume']}x` ʙᴀꜱᴇ)"
        )
    lines.append("\n> ʙᴀᴅᴀʟɴᴇ ᴋᴇ ʟɪʏᴇ ʙᴜᴛᴛᴏɴ ᴅᴀʙᴀᴇɪɴ ʏᴀ `/preset <name>` ʙʜᴇᴊᴇɪɴ.")
    return "\n".join(lines)


def format_volume_text(uid: int) -> str:
    vol = get_user_volume(uid)
    mult = round(vol / 100.0, 2)
    return (
        "🔊 **ᴠᴏʟᴜᴍᴇ ᴀᴅᴊᴜꜱᴛᴍᴇɴᴛ (`0 - 1000`)**\n\n"
        f"> 📊 **ᴄᴜʀʀᴇɴᴛ ᴠᴏʟᴜᴍᴇ:** `{vol}` / `1000` (`{mult}x`)\n"
        "> 💡 **ᴄᴜꜱᴛᴏᴍ ᴠᴀʟᴜᴇ:** `/volume 750` ʙʜᴇᴊᴇɪɴ ʏᴀ ɴᴇᴇᴄʜᴇ ʙᴜᴛᴛᴏɴ ᴅᴀʙᴀᴇɪɴ."
    )


def format_accounts_list() -> str:
    sessions = load_json(config.SESSIONS_FILE, {})
    if not sessions:
        return "📭 **ʟᴏɢɢᴇᴅ-ɪɴ ᴀᴄᴄᴏᴜɴᴛꜱ:**\n\n> ᴀʙʜɪ ᴋᴏɪ ᴀᴄᴄᴏᴜɴᴛ ʟᴏɢɪɴ ɴᴀʜɪ ʜᴀɪ."

    lines = ["👥 **ʟᴏɢɢᴇᴅ-ɪɴ ᴀᴄᴄᴏᴜɴᴛꜱ**\n"]
    for idx, (uid, info) in enumerate(sessions.items(), start=1):
        name = info.get("name") or "Unknown"
        username = info.get("username")
        phone = info.get("phone") or "N/A"
        handle = f"@{username}" if username else "No Username"
        lines.append(
            f"> {idx}. **{name}** (`{handle}`)\n"
            f"> 🆔 ɪᴅ: `{uid}` | 📱 `{phone}`"
        )
    return "\n\n".join(lines)


async def begin_login_flow(uid: int, reply_func):
    if uid in login_states:
        old_client = login_states[uid].get("client")
        if old_client:
            try:
                await old_client.disconnect()
            except Exception:
                pass
        del login_states[uid]

    client = TelegramClient(StringSession(), config.API_ID, config.API_HASH)
    await client.connect()
    login_states[uid] = {"step": "phone", "client": client}
    await reply_func(
        "🔐 **ᴀᴄᴄᴏᴜɴᴛ ʟᴏɢɪɴ**\n\n"
        "> ᴀᴘɴᴀ ᴘʜᴏɴᴇ ɴᴜᴍʙᴇʀ ᴄᴏᴜɴᴛʀʏ ᴄᴏᴅᴇ ᴋᴇ ꜱᴀᴀᴛʜ ʙʜᴇᴊᴇɪɴ (ᴊᴀɪꜱᴇ `+919876543210`)."
    )


@bot.on(events.NewMessage(pattern=r"^/start$"))
async def start_cmd(event):
    await event.respond(
        START_CAPTION,
        file=config.START_IMG,
        buttons=main_buttons(),
    )


@bot.on(events.NewMessage(pattern=r"^/help$"))
async def help_cmd(event):
    await event.respond(HELP_MENU_TEXT, buttons=main_buttons())


@bot.on(events.NewMessage(pattern=r"^/guide$"))
async def guide_cmd(event):
    await event.respond(GUIDE_TEXT, buttons=main_buttons())


@bot.on(events.NewMessage(pattern=r"^/preset(?:\s+(\w+))?$"))
async def preset_cmd(event):
    uid = event.sender_id
    chosen = (event.pattern_match.group(1) or "").strip().lower()

    if not chosen:
        await event.respond(format_presets_text(uid), buttons=preset_buttons())
        return

    if set_user_preset(uid, chosen):
        await event.respond(f"✅ **ᴘʀᴇꜱᴇᴛ ꜱᴇᴛ:** `{chosen}`")
    else:
        valid = ", ".join(f"`{k}`" for k in config.VOICE_PRESETS)
        await event.respond(f"❌ ɢᴀʟᴀᴛ ᴘʀᴇꜱᴇᴛ. ᴜꜱᴇ ᴋᴀʀᴇɪɴ: {valid}")


@bot.on(events.NewMessage(pattern=r"^/volume(?:\s+(-?\d+))?$"))
async def volume_cmd(event):
    uid = event.sender_id
    raw_val = event.pattern_match.group(1)

    if raw_val is None:
        await event.respond(format_volume_text(uid), buttons=volume_buttons(get_user_volume(uid)))
        return

    val = int(raw_val)
    if val < config.MIN_VOLUME or val > config.MAX_VOLUME:
        await event.respond(f"❌ **ᴠᴏʟᴜᴍᴇ `0` ꜱᴇ `1000` ᴋᴇ ʙᴇᴇᴄʜ ʜᴏɴᴀ ᴄʜᴀʜɪʏᴇ.**")
        return

    saved = set_user_volume(uid, val)
    await event.respond(
        f"🔊 **ᴠᴏʟᴜᴍᴇ ꜱᴇᴛ:** `{saved}` / `1000` (`{round(saved / 100.0, 2)}x`)",
        buttons=volume_buttons(saved),
    )


@bot.on(events.NewMessage(pattern=r"^/voiceon$"))
async def voice_on_cmd(event):
    set_voice_enabled(event.sender_id, True)
    await event.respond("🎙️ **ᴠᴏɪᴄᴇ ᴄʜᴀɴɢᴇʀ ᴏɴ** — ᴀʙ ᴠᴏɪᴄᴇ ɴᴏᴛᴇꜱ ᴘʀᴏᴄᴇꜱꜱ ʜᴏɴɢᴇ.")


@bot.on(events.NewMessage(pattern=r"^/voiceoff$"))
async def voice_off_cmd(event):
    set_voice_enabled(event.sender_id, False)
    await event.respond("🔇 **ᴠᴏɪᴄᴇ ᴄʜᴀɴɢᴇʀ ᴏꜰꜰ** — ᴀʙ ᴠᴏɪᴄᴇ ꜰɪʟᴛᴇʀ ʙᴀɴᴅ ʜᴀɪ.")


@bot.on(events.NewMessage(pattern=r"^/login$"))
async def login_cmd(event):
    await begin_login_flow(event.sender_id, event.respond)


@bot.on(events.NewMessage(pattern=r"^/accounts$"))
async def accounts_cmd(event):
    await event.respond(format_accounts_list())


@bot.on(events.NewMessage(pattern=r"^/status$"))
async def status_cmd(event):
    uid = event.sender_id
    sessions = load_json(config.SESSIONS_FILE, {})
    logged_in = str(uid) in sessions
    v_state = "ᴏɴ 🎙️" if is_voice_enabled(uid) else "ᴏꜰꜰ 🔇"
    l_state = "ʟᴏɢɢᴇᴅ ɪɴ ✅" if logged_in else "ɴᴏᴛ ʟᴏɢɢᴇᴅ ɪɴ ❌"
    p_state = get_user_preset(uid)
    vol_state = get_user_volume(uid)
    await event.respond(
        "📊 **ᴀᴘɴᴀ ꜱᴛᴀᴛᴜꜱ**\n\n"
        f"> 🎙️ ᴠᴏɪᴄᴇ ᴄʜᴀɴɢᴇʀ: **{v_state}**\n"
        f"> 🎛️ ᴘʀᴇꜱᴇᴛ: `{p_state}`\n"
        f"> 🔊 ᴠᴏʟᴜᴍᴇ: `{vol_state}` / `1000`\n"
        f"> 🔐 ᴀᴄᴄᴏᴜɴᴛ: **{l_state}**"
    )


@bot.on(events.NewMessage(pattern=r"^/logout$"))
async def logout_cmd(event):
    uid_int = event.sender_id
    uid = str(uid_int)
    sessions = load_json(config.SESSIONS_FILE, {})
    login_states.pop(uid_int, None)
    await vc_manager.stop_user(uid_int)
    if uid in sessions:
        del sessions[uid]
        save_json(config.SESSIONS_FILE, sessions)
        await event.respond("🚪 **ʟᴏɢᴏᴜᴛ ꜱᴜᴄᴄᴇꜱꜱꜰᴜʟ** — ᴀᴘᴋᴀ ꜱᴇꜱꜱɪᴏɴ ʜᴀᴛᴀ ᴅɪʏᴀ ɢᴀʏᴀ ʜᴀɪ.")
    else:
        await event.respond("⚠️ ᴋᴏɪ ꜱᴀᴠᴇᴅ ꜱᴇꜱꜱɪᴏɴ ɴᴀʜɪ ᴍɪʟᴀ.")


@bot.on(events.NewMessage(pattern=r"^/joinvc(?:\s+(-?\d+))?$"))
async def joinvc_cmd(event):
    uid = event.sender_id
    sessions = load_json(config.SESSIONS_FILE, {})
    user_info = sessions.get(str(uid))

    if not user_info or not user_info.get("session_string"):
        await event.respond("⚠️ **ᴘᴇʜʟᴇ `/login` ꜱᴇ ᴀᴄᴄᴏᴜɴᴛ ʟᴏɢɪɴ ᴋᴀʀᴇɪɴ.**")
        return

    raw_chat = event.pattern_match.group(1)
    chat_id = int(raw_chat) if raw_chat else event.chat_id
    if chat_id == uid:
        await event.respond("❌ **ɢʀᴏᴜᴘ/ᴄʜᴀɴɴᴇʟ ᴄʜᴀᴛ ɪᴅ ᴅᴇɪɴ, ᴊᴀɪꜱᴇ `/joinvc -1001234567890`.**")
        return

    audio_source = config.DEFAULT_VC_AUDIO
    downloaded_temp = None

    if event.is_reply:
        reply_msg = await event.get_reply_message()
        if reply_msg and (reply_msg.voice or reply_msg.audio):
            downloaded_temp = os.path.join(config.TEMP_AUDIO_DIR, f"vc_src_{uid}_{reply_msg.id}")
            audio_source = await reply_msg.download_media(file=downloaded_temp)

    if not audio_source or not os.path.exists(audio_source):
        await event.respond(
            "❌ **ᴋᴏɪ ᴀᴜᴅɪᴏ ꜱᴏᴜʀᴄᴇ ɴᴀʜɪ ᴍɪʟᴀ.**\n\n"
            "> ᴋɪꜱɪ ᴠᴏɪᴄᴇ/ᴀᴜᴅɪᴏ ᴍᴇꜱꜱᴀɢᴇ ᴘᴀʀ ʀᴇᴘʟʏ ᴋᴀʀᴋᴇ `/joinvc <chat_id>` ʙʜᴇᴊᴇɪɴ ʏᴀ `DEFAULT_VC_AUDIO` ꜰɪʟᴇ ʀᴀᴋʜᴇɪɴ."
        )
        return

    preset_name = get_user_preset(uid)
    vol_level = get_user_volume(uid)
    filtered_path = os.path.join(config.TEMP_AUDIO_DIR, f"vc_{uid}_{abs(chat_id)}.mp3")
    msg = await event.respond("🎙️ **ᴠᴄ ᴍᴇɪɴ ᴊᴏɪɴ ᴀᴜʀ ꜱᴛʀᴇᴀᴍ ꜱᴛᴀʀᴛ ʜᴏ ʀᴀʜᴀ ʜᴀɪ...**")

    try:
        apply_voice_preset(
            audio_source,
            filtered_path,
            preset_name=preset_name,
            output_format="mp3",
            volume_level=vol_level,
        )
        await vc_manager.join_and_stream(
            uid=uid,
            session_string=user_info["session_string"],
            chat_id=chat_id,
            audio_source=filtered_path,
        )
        await msg.edit(
            f"✅ **ᴠᴄ ꜱᴛʀᴇᴀᴍ ʟɪᴠᴇ**\n\n"
            f"> 🆔 **ᴄʜᴀᴛ:** `{chat_id}`\n"
            f"> 🎛️ **ᴘʀᴇꜱᴇᴛ:** `{preset_name}`\n"
            f"> 🔊 **ᴠᴏʟᴜᴍᴇ:** `{vol_level}` / `1000`"
        )
    except Exception as e:
        if os.path.exists(filtered_path):
            try:
                os.remove(filtered_path)
            except Exception:
                pass
        await msg.edit(f"❌ **ᴠᴄ ᴊᴏɪɴ ꜰᴀɪʟ ʜᴜᴀ:** `{e}`")
    finally:
        if downloaded_temp and os.path.exists(downloaded_temp):
            try:
                os.remove(downloaded_temp)
            except Exception:
                pass


@bot.on(events.NewMessage(pattern=r"^/leavevc(?:\s+(-?\d+))?$"))
async def leavevc_cmd(event):
    uid = event.sender_id
    raw_chat = event.pattern_match.group(1)
    chat_id = int(raw_chat) if raw_chat else event.chat_id

    left = await vc_manager.leave_vc(uid, chat_id)
    if left:
        await event.respond(f"🚪 **ᴠᴄ ꜱᴇ ʟᴇᴀᴠᴇ ᴋᴀʀ ᴅɪʏᴀ ɢᴀʏᴀ (`{chat_id}`).**")
    else:
        await event.respond("⚠️ **ɪꜱ ᴄʜᴀᴛ ᴍᴇɪɴ ᴋᴏɪ ᴀᴄᴛɪᴠᴇ ᴠᴄ ꜱᴛʀᴇᴀᴍ ɴᴀʜɪ ᴍɪʟᴀ.**")


@bot.on(events.CallbackQuery)
async def callback_handler(event):
    data = event.data
    uid = event.sender_id

    if data == b"menu_help":
        await event.answer("Help Menu")
        await event.respond(HELP_MENU_TEXT)
    elif data == b"menu_guide":
        await event.answer("Guide")
        await event.respond(GUIDE_TEXT)
    elif data == b"menu_presets":
        await event.answer("Presets")
        await event.respond(format_presets_text(uid), buttons=preset_buttons())
    elif data == b"menu_volume":
        await event.answer("Volume")
        await event.respond(format_volume_text(uid), buttons=volume_buttons(get_user_volume(uid)))
    elif data.startswith(b"set_preset:"):
        pname = data.split(b":", 1)[1].decode("utf-8", errors="ignore")
        if set_user_preset(uid, pname):
            await event.answer(f"Preset: {pname}")
            await event.respond(f"✅ **ᴘʀᴇꜱᴇᴛ ꜱᴇᴛ:** `{pname}`")
        else:
            await event.answer("Invalid preset", alert=True)
    elif data.startswith(b"set_vol:") or data.startswith(b"step_vol:"):
        raw_num = data.split(b":", 1)[1].decode("utf-8", errors="ignore")
        try:
            saved = set_user_volume(uid, int(raw_num))
            await event.answer(f"Volume: {saved}/1000")
            try:
                await event.edit(format_volume_text(uid), buttons=volume_buttons(saved))
            except Exception:
                await event.respond(format_volume_text(uid), buttons=volume_buttons(saved))
        except Exception:
            await event.answer("Invalid volume", alert=True)
    elif data == b"voice_on":
        set_voice_enabled(uid, True)
        await event.answer("Voice Changer ON")
        await event.respond("🎙️ **ᴠᴏɪᴄᴇ ᴄʜᴀɴɢᴇʀ ᴏɴ** ᴋᴀʀ ᴅɪʏᴀ ɢᴀʏᴀ ʜᴀɪ.")
    elif data == b"voice_off":
        set_voice_enabled(uid, False)
        await event.answer("Voice Changer OFF")
        await event.respond("🔇 **ᴠᴏɪᴄᴇ ᴄʜᴀɴɢᴇʀ ᴏꜰꜰ** ᴋᴀʀ ᴅɪʏᴀ ɢᴀʏᴀ ʜᴀɪ.")
    elif data == b"start_login":
        await event.answer("Login")
        await begin_login_flow(uid, event.respond)
    elif data == b"show_accounts":
        await event.answer("Accounts")
        await event.respond(format_accounts_list())


@bot.on(events.NewMessage)
async def message_router(event):
    if event.text and event.text.startswith("/"):
        return

    uid = event.sender_id

    # 1. Login steps
    if uid in login_states:
        state = login_states[uid]
        step = state["step"]
        client: TelegramClient = state["client"]
        text = (event.text or "").strip()

        if step == "phone":
            try:
                sent = await client.send_code_request(text)
                state["phone"] = text
                state["phone_code_hash"] = sent.phone_code_hash
                state["step"] = "code"
                await event.respond("📩 **ᴏᴛᴘ ʙʜᴇᴊᴇɪɴ** — ᴛᴇʟᴇɢʀᴀᴍ ꜱᴇ ᴀᴀʏᴀ ᴄᴏᴅᴇ ʟɪᴋʜᴇɪɴ.")
            except Exception as e:
                await client.disconnect()
                del login_states[uid]
                await event.respond(f"❌ ᴄᴏᴅᴇ ʙʜᴇᴊɴᴇ ᴍᴇɪɴ ᴇʀʀᴏʀ: `{e}`")
            return

        if step == "code":
            code = text.replace(" ", "")
            try:
                await client.sign_in(
                    phone=state["phone"],
                    code=code,
                    phone_code_hash=state["phone_code_hash"],
                )
                me = await client.get_me()
                full_name = " ".join(
                    part for part in [getattr(me, "first_name", ""), getattr(me, "last_name", "")] if part
                ) or "User"
                session_str = client.session.save()

                sessions = load_json(config.SESSIONS_FILE, {})
                sessions[str(uid)] = {
                    "phone": state["phone"],
                    "name": full_name,
                    "username": getattr(me, "username", None) if isinstance(me, User) else None,
                    "session_string": session_str,
                }
                save_json(config.SESSIONS_FILE, sessions)

                await client.disconnect()
                del login_states[uid]
                await event.respond(f"✅ **ʟᴏɢɪɴ ꜱᴜᴄᴄᴇꜱꜱꜰᴜʟ** — `{full_name}` ꜱᴀᴠᴇ ʜᴏ ɢᴀʏᴀ.")
            except SessionPasswordNeededError:
                state["step"] = "2fa"
                await event.respond("🔑 **2ꜰᴀ ᴘᴀꜱꜱᴡᴏʀᴅ ʙʜᴇᴊᴇɪɴ** — ᴀᴘɴᴀ ᴄʟᴏᴜᴅ ᴘᴀꜱꜱᴡᴏʀᴅ ʟɪᴋʜᴇɪɴ.")
            except Exception as e:
                await client.disconnect()
                del login_states[uid]
                await event.respond(f"❌ ʟᴏɢɪɴ ꜰᴀɪʟ ʜᴜᴀ: `{e}`")
            return

        if step == "2fa":
            try:
                await client.sign_in(password=text)
                me = await client.get_me()
                full_name = " ".join(
                    part for part in [getattr(me, "first_name", ""), getattr(me, "last_name", "")] if part
                ) or "User"
                session_str = client.session.save()

                sessions = load_json(config.SESSIONS_FILE, {})
                sessions[str(uid)] = {
                    "phone": state["phone"],
                    "name": full_name,
                    "username": getattr(me, "username", None) if isinstance(me, User) else None,
                    "session_string": session_str,
                }
                save_json(config.SESSIONS_FILE, sessions)

                await client.disconnect()
                del login_states[uid]
                await event.respond(f"✅ **2ꜰᴀ ʟᴏɢɪɴ ꜱᴜᴄᴄᴇꜱꜱꜰᴜʟ** — `{full_name}` ꜱᴀᴠᴇ ʜᴏ ɢᴀʏᴀ.")
            except Exception as e:
                await client.disconnect()
                del login_states[uid]
                await event.respond(f"❌ 2ꜰᴀ ʟᴏɢɪɴ ꜰᴀɪʟ ʜᴜᴀ: `{e}`")
            return

    # 2. Voice note / audio processing
    if event.voice or event.audio:
        if not is_voice_enabled(uid):
            await event.respond("🔇 ᴠᴏɪᴄᴇ ᴄʜᴀɴɢᴇʀ ᴀʙʜɪ **ᴏꜰꜰ** ʜᴀɪ. ᴄʜᴀʟᴜ ᴋᴀʀɴᴇ ᴋᴇ ʟɪʏᴇ `/voiceon` ʙʜᴇᴊᴇɪɴ.")
            return

        preset_name = get_user_preset(uid)
        vol_level = get_user_volume(uid)
        in_file = os.path.join(config.TEMP_AUDIO_DIR, f"in_{uid}_{event.id}.ogg")
        out_file = os.path.join(config.TEMP_AUDIO_DIR, f"out_{uid}_{event.id}.ogg")
        try:
            await event.download_media(file=in_file)
            apply_voice_preset(in_file, out_file, preset_name=preset_name, volume_level=vol_level)
            await event.respond(
                file=out_file,
                voice_note=bool(event.voice),
                caption=f"🎙️ **ɴᴏᴠᴀ ᴠᴏɪᴄᴇ** (`{preset_name}` | ᴠᴏʟ: `{vol_level}/1000`)",
            )
        except Exception as e:
            await event.respond(f"❌ ᴀᴜᴅɪᴏ ᴘʀᴏᴄᴇꜱꜱ ᴇʀʀᴏʀ: `{e}`")
        finally:
            for path in (in_file, out_file):
                if os.path.exists(path):
                    os.remove(path)


async def health_handler(request):
    return web.Response(text="OK", status=200)


async def start_http_server():
    app = web.Application()
    app.router.add_get("/", health_handler)
    app.router.add_get("/health", health_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", config.PORT)
    await site.start()


async def main():
    await start_http_server()
    await bot.start(bot_token=config.BOT_TOKEN)
    print("Nova Voice Bot + HTTP server started...")
    await bot.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())
