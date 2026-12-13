import asyncio
import json
import os
import shutil
import subprocess
from aiohttp import web
from telethon import Button, TelegramClient, events
from telethon.errors import SessionPasswordNeededError
from telethon.sessions import StringSession
from telethon.tl.types import User

import config
from vc_manager import vc_manager

os.makedirs(config.TEMP_AUDIO_DIR, exist_ok=True)


def cleanup_temp_file(path: str | None) -> None:
    if not path:
        return
    try:
        if os.path.exists(path):
            os.remove(path)
    except Exception:
        pass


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
    tmp_path = f"{path}.tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp_path, path)
    except Exception:
        cleanup_temp_file(tmp_path)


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


def get_user_target_group(uid: int) -> int | None:
    raw = get_user_cfg(uid).get("target_group")
    if raw is None:
        return None
    try:
        return int(raw)
    except Exception:
        return None


def set_user_target_group(uid: int, chat_id: int | None) -> None:
    update_user_cfg(uid, "target_group", chat_id)


def run_ffmpeg_sync(
    input_path: str,
    output_path: str,
    preset_name: str = config.DEFAULT_PRESET,
    output_format: str | None = None,
    volume_level: int | None = None,
) -> None:
    preset = config.VOICE_PRESETS.get(preset_name) or config.VOICE_PRESETS[config.DEFAULT_PRESET]
    pitch = float(preset["pitch"])
    preset_vol = float(preset["volume"])
    highpass = max(85, int(preset.get("highpass", 90)))
    lowpass = max(12000, int(preset.get("lowpass", 15000)))
    bass_gain = float(preset.get("bass_gain", 4.5))
    use_echo = bool(preset.get("echo", False))

    level = (
        config.DEFAULT_VOLUME_LEVEL
        if volume_level is None
        else max(config.MIN_VOLUME, min(config.MAX_VOLUME, int(volume_level)))
    )
    # Phone-mic style strong boost: 100 = 2.0x, 1000 = 20.0x, 2000 = 40.0x
    user_mult = (level / 100.0) * 2.0
    final_vol = round(preset_vol * user_mult, 3)

    shifted_rate = int(config.SAMPLE_RATE * pitch)
    tempo = max(0.5, min(2.0, 1.0 / pitch)) if pitch > 0 else 1.0

    filters = [
        f"asetrate={shifted_rate}",
        f"aresample={config.SAMPLE_RATE}",
        f"atempo={tempo:.4f}",
        f"highpass=f={highpass}",
        f"equalizer=f=150:width_type=o:width=1.2:g={bass_gain}",
        "equalizer=f=2600:width_type=o:width=1.5:g=5.0",
        f"lowpass=f={lowpass}",
        "acompressor=threshold=-26dB:ratio=8:attack=3:release=60",
        f"volume={final_vol}",
        "alimiter=limit=0.995:attack=1:release=25",
    ]
    if use_echo:
        filters.append("aecho=0.8:0.7:35:0.15")

    cmd = ["ffmpeg", "-y", "-i", input_path, "-af", ",".join(filters)]
    if output_format == "mp3":
        cmd.extend(["-b:a", "192k", "-f", "mp3"])
    else:
        cmd.extend(["-c:a", "libopus", "-b:a", "128k"])
    cmd.append(output_path)

    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        err_tail = (proc.stderr or "").strip().splitlines()[-3:]
        raise RuntimeError(" | ".join(err_tail) if err_tail else "ffmpeg failed")


async def apply_voice_preset(
    input_path: str,
    output_path: str,
    preset_name: str = config.DEFAULT_PRESET,
    output_format: str | None = None,
    volume_level: int | None = None,
) -> None:
    await asyncio.to_thread(
        run_ffmpeg_sync,
        input_path,
        output_path,
        preset_name,
        output_format,
        volume_level,
    )


START_CAPTION = (
    "🎙️ **ɴᴏᴠᴀ ᴠᴏɪᴄᴇ ʙᴏᴛ**\n\n"
    "> ⚡ ꜰᴀꜱᴛ ᴠᴄ ᴊᴏɪɴ + ᴄʀᴀꜱʜ-ꜱᴀꜰᴇ ʀᴜɴᴛɪᴍᴇ\n"
    "> 🔊 ᴠᴏʟᴜᴍᴇ ᴄᴏɴᴛʀᴏʟ (`0 - 2000`) & 3 ʙʜᴀʀɪ ᴘʀᴇꜱᴇᴛꜱ\n"
    "> 🎯 `/setgroup` & `/leavegroup` ꜰᴏʀ ᴀᴜᴛᴏ-ᴠᴄ ᴘʟᴀʏ\n\n"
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
    "> 🔹 `/volume <0-2000>` — ᴠᴏʟᴜᴍᴇ ᴀᴅᴊᴜꜱᴛ ᴋᴀʀᴇɪɴ\n"
    "> 🔹 `/setgroup <chat_id>` — ᴛᴀʀɢᴇᴛ ɢʀᴏᴜᴘ ꜱᴇᴛ ᴋᴀʀᴇɪɴ\n"
    "> 🔹 `/leavegroup` — ɢʀᴏᴜᴘ ᴠᴄ ꜱᴇ ʟᴇᴀᴠᴇ & ᴄʟᴇᴀʀ\n"
    "> 🔹 `/joinvc [chat_id]` — ᴠᴄ ᴍᴇɪɴ ꜰᴀꜱᴛ ꜱᴛʀᴇᴀᴍ\n"
    "> 🔹 `/leavevc [chat_id]` — ᴠᴄ ꜱᴇ ʟᴇᴀᴠᴇ\n"
    "> 🔹 `/livevc <chat_id> <url>` — ʟɪᴠᴇ ꜱᴛʀᴇᴀᴍ ꜱᴛᴀʀᴛ\n"
    "> 🔹 `/stoplive [chat_id]` — ʟɪᴠᴇ ꜱᴛʀᴇᴀᴍ ꜱᴛᴏᴘ\n"
    "> 🔹 `/voiceon` & `/voiceoff` — ᴠᴏɪᴄᴇ ꜰɪʟᴛᴇʀ ᴏɴ/ᴏꜰꜰ\n"
    "> 🔹 `/login`, `/accounts`, `/status`, `/logout`"
)

GUIDE_TEXT = (
    "📘 **ᴄᴏᴍᴘʟᴇᴛᴇ ɢᴜɪᴅᴇ**\n\n"
    "> 1️⃣ **ɢʀᴏᴜᴘ ꜱᴇᴛ ᴋᴀʀᴇɪɴ:** `/setgroup -1001234567890` ʙʜᴇᴊᴇɪɴ (ʏᴀ ɢʀᴏᴜᴘ ᴍᴇɪɴ `/setgroup`).\n"
    "> 2️⃣ **ᴠᴏɪᴄᴇ ɴᴏᴛᴇ ʙʜᴇᴊᴇɪɴ:** ᴀʙ ᴊᴏ ʙʜɪ ᴠᴏɪᴄᴇ/ᴀᴜᴅɪᴏ ʙʜᴇᴊᴇɴɢᴇ, ᴡᴏ ᴘʀᴏᴄᴇꜱꜱ ʜᴏᴋᴀʀ ᴀᴜᴛᴏᴍᴀᴛɪᴄᴀʟʟʏ ꜱᴀᴠᴇᴅ ɢʀᴏᴜᴘ ᴋɪ ᴠᴄ ᴍᴇɪɴ ᴘʟᴀʏ ʜᴏɢᴀ.\n"
    "> 3️⃣ **ɢʀᴏᴜᴘ ʙᴀᴅᴀʟɴᴀ / ʟᴇᴀᴠᴇ:** ɴᴀʏᴇ ɢʀᴏᴜᴘ ᴋᴇ ʟɪʏᴇ `/setgroup <new_id>` ᴀᴜʀ ɴɪᴋᴀʟɴᴇ ᴋᴇ ʟɪʏᴇ `/leavegroup`.\n"
    "> 4️⃣ **ᴠᴏʟᴜᴍᴇ (`0-2000`):** `/volume 1500` ʏᴀ ʙᴜᴛᴛᴏɴꜱ ꜱᴇ ᴀᴅᴊᴜꜱᴛ ᴋᴀʀᴇɪɴ."
)


def main_buttons():
    return [
        [
            Button.inline("📜 ʜᴇʟᴘ ᴍᴇɴᴜ", data=b"menu_help"),
            Button.inline("📘 ɢᴜɪᴅᴇ", data=b"menu_guide"),
        ],
        [
            Button.inline("🎛️ ᴘʀᴇꜱᴇᴛꜱ", data=b"menu_presets"),
            Button.inline("🔊 ᴠᴏʟᴜᴍᴇ (0-2000)", data=b"menu_volume"),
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
            Button.inline("500", data=b"set_vol:500"),
        ],
        [
            Button.inline("1000", data=b"set_vol:1000"),
            Button.inline("1500", data=b"set_vol:1500"),
            Button.inline("🔥 2000", data=b"set_vol:2000"),
        ],
        [
            Button.inline("➖ -200", data=f"step_vol:{max(0, current_vol - 200)}".encode()),
            Button.inline("➕ +200", data=f"step_vol:{min(2000, current_vol + 200)}".encode()),
        ],
    ]


bot = TelegramClient("nova_voice_bot_runner", config.API_ID, config.API_HASH)
login_states: dict[int, dict] = {}


def format_presets_text(uid: int) -> str:
    current = get_user_preset(uid)
    vol = get_user_volume(uid)
    lines = [f"🎛️ **3 ᴠᴏɪᴄᴇ ᴘʀᴇꜱᴇᴛꜱ** (ᴀᴄᴛɪᴠᴇ: `{current}` | ᴠᴏʟ: `{vol}/{config.MAX_VOLUME}`)\n"]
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
        f"🔊 **ᴠᴏʟᴜᴍᴇ ᴀᴅᴊᴜꜱᴛᴍᴇɴᴛ (`0 - {config.MAX_VOLUME}`)**\n\n"
        f"> 📊 **ᴄᴜʀʀᴇɴᴛ ᴠᴏʟᴜᴍᴇ:** `{vol}` / `{config.MAX_VOLUME}` (`{mult}x`)\n"
        "> 💡 **ᴄᴜꜱᴛᴏᴍ ᴠᴀʟᴜᴇ:** `/volume 1500` ʙʜᴇᴊᴇɪɴ ʏᴀ ɴᴇᴇᴄʜᴇ ʙᴜᴛᴛᴏɴ ᴅᴀʙᴀᴇɪɴ."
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


async def stream_audio_to_vc(
    event,
    uid: int,
    chat_id: int,
    audio_source: str,
    downloaded_temp: str | None = None,
    precomputed_mp3: str | None = None,
):
    sessions = load_json(config.SESSIONS_FILE, {})
    user_info = sessions.get(str(uid))
    if not user_info or not user_info.get("session_string"):
        await event.respond("⚠️ **ᴘᴇʜʟᴇ `/login` ꜱᴇ ᴀᴄᴄᴏᴜɴᴛ ʟᴏɢɪɴ ᴋᴀʀᴇɪɴ.**")
        cleanup_temp_file(downloaded_temp)
        cleanup_temp_file(precomputed_mp3)
        return

    preset_name = get_user_preset(uid)
    vol_level = get_user_volume(uid)
    filtered_path = precomputed_mp3 or os.path.join(
        config.TEMP_AUDIO_DIR, f"vc_{uid}_{abs(chat_id)}.mp3"
    )
    status_msg = await event.respond("⚡ **ᴠᴄ ᴍᴇɪɴ ꜰᴀꜱᴛ ᴊᴏɪɴ ᴀᴜʀ ꜱᴛʀᴇᴀᴍ ʜᴏ ʀᴀʜᴀ ʜᴀɪ...**")

    try:
        if not precomputed_mp3:
            await apply_voice_preset(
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
        await status_msg.edit(
            f"✅ **ᴠᴄ ꜱᴛʀᴇᴀᴍ ʟɪᴠᴇ**\n\n"
            f"> 🆔 **ɢʀᴏᴜᴘ:** `{chat_id}`\n"
            f"> 🎛️ **ᴘʀᴇꜱᴇᴛ:** `{preset_name}`\n"
            f"> 🔊 **ᴠᴏʟᴜᴍᴇ:** `{vol_level}` / `{config.MAX_VOLUME}`"
        )
    except Exception as e:
        cleanup_temp_file(filtered_path)
        await status_msg.edit(f"❌ **ᴠᴄ ꜱᴛʀᴇᴀᴍ ꜰᴀɪʟ ʜᴜᴀ:** `{e}`")
    finally:
        cleanup_temp_file(downloaded_temp)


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
        await event.respond(f"❌ **ᴠᴏʟᴜᴍᴇ `{config.MIN_VOLUME}` ꜱᴇ `{config.MAX_VOLUME}` ᴋᴇ ʙᴇᴇᴄʜ ʜᴏɴᴀ ᴄʜᴀʜɪʏᴇ.**")
        return

    saved = set_user_volume(uid, val)
    await event.respond(
        f"🔊 **ᴠᴏʟᴜᴍᴇ ꜱᴇᴛ:** `{saved}` / `{config.MAX_VOLUME}` (`{round(saved / 100.0, 2)}x`)",
        buttons=volume_buttons(saved),
    )


@bot.on(events.NewMessage(pattern=r"^/setgroup(?:\s+(-?\d+))?$"))
async def setgroup_cmd(event):
    uid = event.sender_id
    raw_chat = event.pattern_match.group(1)
    chat_id = int(raw_chat) if raw_chat else event.chat_id

    if chat_id == uid:
        await event.respond("❌ **ɢʀᴏᴜᴘ/ᴄʜᴀɴɴᴇʟ ᴄʜᴀᴛ ɪᴅ ᴅᴇɪɴ, ᴊᴀɪꜱᴇ `/setgroup -1001234567890` ʏᴀ ɢʀᴏᴜᴘ ᴋᴇ ᴀɴᴅᴀʀ `/setgroup` ʙʜᴇᴊᴇɪɴ.**")
        return

    set_user_target_group(uid, chat_id)

    sessions = load_json(config.SESSIONS_FILE, {})
    user_info = sessions.get(str(uid))
    if user_info and user_info.get("session_string"):
        asyncio.create_task(vc_manager.prewarm(uid, user_info["session_string"]))

    await event.respond(
        f"✅ **ᴛᴀʀɢᴇᴛ ɢʀᴏᴜᴘ ꜱᴇᴛ ʜᴏ ɢᴀʏᴀ**\n\n"
        f"> 🆔 **ɢʀᴏᴜᴘ ɪᴅ:** `{chat_id}`\n"
        "> ⚡ ᴀʙ ᴊᴀʙ ʙʜɪ ᴀᴜᴅɪᴏ/ᴠᴏɪᴄᴇ ɴᴏᴛᴇ ʙʜᴇᴊᴇɴɢᴇ, ᴡᴏ ᴀᴜᴛᴏᴍᴀᴛɪᴄᴀʟʟʏ ɪꜱɪ ɢʀᴏᴜᴘ ᴋɪ ᴠᴄ ᴍᴇɪɴ ᴘʟᴀʏ ʜᴏɢᴀ."
    )


@bot.on(events.NewMessage(pattern=r"^/leave(?:\s*group)?(?:\s+(-?\d+))?$"))
async def leavegroup_cmd(event):
    uid = event.sender_id
    raw_chat = event.pattern_match.group(1)
    saved_chat = get_user_target_group(uid)
    chat_id = int(raw_chat) if raw_chat else (saved_chat if saved_chat else event.chat_id)

    left = await vc_manager.leave_vc(uid, chat_id)
    if saved_chat == chat_id or not raw_chat:
        set_user_target_group(uid, None)

    if left:
        await event.respond(f"🚪 **ɢʀᴏᴜᴘ ᴠᴄ ꜱᴇ ʟᴇᴀᴠᴇ ᴋᴀʀ ᴅɪʏᴀ ɢᴀʏᴀ (`{chat_id}`).**")
    else:
        await event.respond(f"ℹ️ **ᴛᴀʀɢᴇᴛ ɢʀᴏᴜᴘ ᴄʟᴇᴀʀ ᴋᴀʀ ᴅɪʏᴀ ɢᴀʏᴀ (`{chat_id}`).**")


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
    grp_state = get_user_target_group(uid) or "ɴᴏᴛ ꜱᴇᴛ"
    await event.respond(
        "📊 **ᴀᴘɴᴀ ꜱᴛᴀᴛᴜꜱ**\n\n"
        f"> 🎙️ ᴠᴏɪᴄᴇ ᴄʜᴀɴɢᴇʀ: **{v_state}**\n"
        f"> 🎛️ ᴘʀᴇꜱᴇᴛ: `{p_state}`\n"
        f"> 🔊 ᴠᴏʟᴜᴍᴇ: `{vol_state}` / `{config.MAX_VOLUME}`\n"
        f"> 🎯 ᴛᴀʀɢᴇᴛ ɢʀᴏᴜᴘ: `{grp_state}`\n"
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
    raw_chat = event.pattern_match.group(1)
    chat_id = int(raw_chat) if raw_chat else (get_user_target_group(uid) or event.chat_id)

    if chat_id == uid:
        await event.respond("❌ **ᴘᴇʜʟᴇ `/setgroup -1001234567890` ꜱᴇ ɢʀᴏᴜᴘ ꜱᴇᴛ ᴋᴀʀᴇɪɴ ʏᴀ `/joinvc -1001234567890` ʙʜᴇᴊᴇɪɴ.**")
        return

    if raw_chat:
        set_user_target_group(uid, chat_id)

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
            "> ᴋɪꜱɪ ᴠᴏɪᴄᴇ/ᴀᴜᴅɪᴏ ᴍᴇꜱꜱᴀɢᴇ ᴘᴀʀ ʀᴇᴘʟʏ ᴋᴀʀᴋᴇ `/joinvc` ʙʜᴇᴊᴇɪɴ ʏᴀ ꜱɪᴅʜᴀ ᴠᴏɪᴄᴇ ɴᴏᴛᴇ ʙʜᴇᴊᴇɪɴ."
        )
        return

    await stream_audio_to_vc(event, uid, chat_id, audio_source, downloaded_temp)


@bot.on(events.NewMessage(pattern=r"^/leavevc(?:\s+(-?\d+))?$"))
async def leavevc_cmd(event):
    uid = event.sender_id
    raw_chat = event.pattern_match.group(1)
    chat_id = int(raw_chat) if raw_chat else (get_user_target_group(uid) or event.chat_id)

    left = await vc_manager.leave_vc(uid, chat_id)
    if left:
        await event.respond(f"🚪 **ᴠᴄ ꜱᴇ ʟᴇᴀᴠᴇ ᴋᴀʀ ᴅɪʏᴀ ɢᴀʏᴀ (`{chat_id}`).**")
    else:
        await event.respond("⚠️ **ɪꜱ ᴄʜᴀᴛ ᴍᴇɪɴ ᴋᴏɪ ᴀᴄᴛɪᴠᴇ ᴠᴄ ꜱᴛʀᴇᴀᴍ ɴᴀʜɪ ᴍɪʟᴀ.**")


@bot.on(events.NewMessage(pattern=r"^/livevc(?:\s+(-?\d+))?(?:\s+(.+))?$"))
async def livevc_cmd(event):
    uid = event.sender_id
    sessions = load_json(config.SESSIONS_FILE, {})
    user_info = sessions.get(str(uid))

    if not user_info or not user_info.get("session_string"):
        await event.respond("⚠️ **ᴘᴇʜʟᴇ `/login` ꜱᴇ ᴀᴄᴄᴏᴜɴᴛ ʟᴏɢɪɴ ᴋᴀʀᴇɪɴ.**")
        return

    raw_chat = event.pattern_match.group(1)
    chat_id = int(raw_chat) if raw_chat else (get_user_target_group(uid) or event.chat_id)
    if chat_id == uid:
        await event.respond("❌ **ɢʀᴏᴜᴘ/ᴄʜᴀɴɴᴇʟ ᴄʜᴀᴛ ɪᴅ ᴅᴇɪɴ, ᴊᴀɪꜱᴇ `/livevc -1001234567890 <url>`**")
        return

    source_arg = (event.pattern_match.group(2) or "").strip()
    if not source_arg:
        await event.respond(
            "❌ **ʟɪᴠᴇ ꜱᴛʀᴇᴀᴍ ᴜʀʟ ʏᴀ ꜱᴏᴜʀᴄᴇ ᴅᴇɪɴ.**\n\n"
            "> ᴜꜱᴀɢᴇ: `/livevc -1001234567890 https://example.com/live_audio`"
        )
        return

    msg = await event.respond("⚡ **ʟɪᴠᴇ ᴠᴄ ꜱᴛʀᴇᴀᴍ ꜱᴛᴀʀᴛ ʜᴏ ʀᴀʜᴀ ʜᴀɪ...**")
    try:
        await vc_manager.start_live_stream(
            uid=uid,
            session_string=user_info["session_string"],
            chat_id=chat_id,
            live_source=source_arg,
        )
        await msg.edit(
            f"✅ **ʟɪᴠᴇ ᴠᴄ ꜱᴛʀᴇᴀᴍ ᴀᴄᴛɪᴠᴇ**\n\n"
            f"> 🆔 **ᴄʜᴀᴛ:** `{chat_id}`\n"
            f"> 🔗 **ꜱᴏᴜʀᴄᴇ:** `{source_arg}`"
        )
    except Exception as e:
        await msg.edit(f"❌ **ʟɪᴠᴇ ᴠᴄ ꜰᴀɪʟ ʜᴜᴀ:** `{e}`")


@bot.on(events.NewMessage(pattern=r"^/stoplive(?:\s+(-?\d+))?$"))
async def stoplive_cmd(event):
    uid = event.sender_id
    raw_chat = event.pattern_match.group(1)
    chat_id = int(raw_chat) if raw_chat else (get_user_target_group(uid) or event.chat_id)

    left = await vc_manager.leave_vc(uid, chat_id)
    if left:
        await event.respond(f"🛑 **ʟɪᴠᴇ ᴠᴄ ꜱᴛʀᴇᴀᴍ ʙᴀɴᴅ ᴋᴀʀ ᴅɪʏᴀ ɢᴀʏᴀ (`{chat_id}`).**")
    else:
        await event.respond("⚠️ **ɪꜱ ᴄʜᴀᴛ ᴍᴇɪɴ ᴋᴏɪ ᴀᴄᴛɪᴠᴇ ʟɪᴠᴇ ꜱᴛʀᴇᴀᴍ ɴᴀʜɪ ᴍɪʟᴀ.**")


@bot.on(events.CallbackQuery)
async def callback_handler(event):
    try:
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
                await event.answer(f"Volume: {saved}/{config.MAX_VOLUME}")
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
    except Exception as e:
        try:
            await event.answer("Error occurred", alert=False)
        except Exception:
            pass
        print(f"Callback error: {e}")


@bot.on(events.NewMessage)
async def message_router(event):
    if event.text and event.text.startswith("/"):
        return

    uid = event.sender_id

    try:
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
                    try:
                        await client.disconnect()
                    except Exception:
                        pass
                    login_states.pop(uid, None)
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

                    try:
                        await client.disconnect()
                    except Exception:
                        pass
                    login_states.pop(uid, None)
                    asyncio.create_task(vc_manager.prewarm(uid, session_str))
                    await event.respond(f"✅ **ʟᴏɢɪɴ ꜱᴜᴄᴄᴇꜱꜱꜰᴜʟ** — `{full_name}` ꜱᴀᴠᴇ ʜᴏ ɢᴀʏᴀ.")
                except SessionPasswordNeededError:
                    state["step"] = "2fa"
                    await event.respond("🔑 **2ꜰᴀ ᴘᴀꜱꜱᴡᴏʀᴅ ʙʜᴇᴊᴇɪɴ** — ᴀᴘɴᴀ ᴄʟᴏᴜᴅ ᴘᴀꜱꜱᴡᴏʀᴅ ʟɪᴋʜᴇɪɴ.")
                except Exception as e:
                    try:
                        await client.disconnect()
                    except Exception:
                        pass
                    login_states.pop(uid, None)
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

                    try:
                        await client.disconnect()
                    except Exception:
                        pass
                    login_states.pop(uid, None)
                    asyncio.create_task(vc_manager.prewarm(uid, session_str))
                    await event.respond(f"✅ **2ꜰᴀ ʟᴏɢɪɴ ꜱᴜᴄᴄᴇꜱꜱꜰᴜʟ** — `{full_name}` ꜱᴀᴠᴇ ʜᴏ ɢᴀʏᴀ.")
                except Exception as e:
                    try:
                        await client.disconnect()
                    except Exception:
                        pass
                    login_states.pop(uid, None)
                    await event.respond(f"❌ 2ꜰᴀ ʟᴏɢɪɴ ꜰᴀɪʟ ʜᴜᴀ: `{e}`")
                return

        # 2. Voice note / audio processing + fast auto target-group VC stream
        if event.voice or event.audio:
            if not is_voice_enabled(uid):
                await event.respond("🔇 ᴠᴏɪᴄᴇ ᴄʜᴀɴɢᴇʀ ᴀʙʜɪ **ᴏꜰꜰ** ʜᴀɪ. ᴄʜᴀʟᴜ ᴋᴀʀɴᴇ ᴋᴇ ʟɪʏᴇ `/voiceon` ʙʜᴇᴊᴇɪɴ.")
                return

            preset_name = get_user_preset(uid)
            vol_level = get_user_volume(uid)
            target_chat = get_user_target_group(uid)

            in_file = os.path.join(config.TEMP_AUDIO_DIR, f"in_{uid}_{event.id}.ogg")
            out_ogg = os.path.join(config.TEMP_AUDIO_DIR, f"out_{uid}_{event.id}.ogg")
            out_mp3 = (
                os.path.join(config.TEMP_AUDIO_DIR, f"vc_{uid}_{abs(target_chat)}.mp3")
                if target_chat
                else None
            )

            try:
                await event.download_media(file=in_file)
                await apply_voice_preset(
                    in_file,
                    out_ogg,
                    preset_name=preset_name,
                    output_format=None,
                    volume_level=vol_level,
                )
                await event.respond(
                    file=out_ogg,
                    voice_note=bool(event.voice),
                    caption=f"🎙️ **ɴᴏᴠᴀ ᴠᴏɪᴄᴇ** (`{preset_name}` | ᴠᴏʟ: `{vol_level}/{config.MAX_VOLUME}`)",
                )

                if target_chat and out_mp3:
                    sessions = load_json(config.SESSIONS_FILE, {})
                    user_info = sessions.get(str(uid))
                    if user_info and user_info.get("session_string"):
                        shutil.copyfile(out_ogg, out_mp3)
                        await vc_manager.join_and_stream(
                            uid=uid,
                            session_string=user_info["session_string"],
                            chat_id=target_chat,
                            audio_source=out_mp3,
                        )
            except Exception as e:
                await event.respond(f"❌ ᴀᴜᴅɪᴏ ᴘʀᴏᴄᴇꜱꜱ / ᴠᴄ ᴇʀʀᴏʀ: `{e}`")
            finally:
                cleanup_temp_file(in_file)
                cleanup_temp_file(out_ogg)
    except Exception as e:
        print(f"Message router error: {e}")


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
    while True:
        try:
            asyncio.run(main())
        except KeyboardInterrupt:
            break
        except Exception as e:
            print(f"Runner recovered from crash: {e}")
