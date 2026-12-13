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


def is_voice_enabled(uid: int) -> bool:
    settings = load_json(config.SETTINGS_FILE, {})
    user_cfg = settings.get(str(uid), {})
    return bool(user_cfg.get("voice_enabled", True))


def set_voice_enabled(uid: int, enabled: bool) -> None:
    settings = load_json(config.SETTINGS_FILE, {})
    key = str(uid)
    if key not in settings or not isinstance(settings[key], dict):
        settings[key] = {}
    settings[key]["voice_enabled"] = enabled
    save_json(config.SETTINGS_FILE, settings)


def normal_deep_loud_voice(input_path: str, output_path: str) -> None:
    deep_rate = int(config.SAMPLE_RATE * config.PITCH_FACTOR)
    filter_chain = (
        f"asetrate={deep_rate},"
        f"aresample={config.SAMPLE_RATE},"
        f"volume={config.VOLUME_FACTOR}"
    )
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        input_path,
        "-af",
        filter_chain,
        output_path,
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


START_CAPTION = (
    "🎙️ **ɴᴏᴠᴀ ᴠᴏɪᴄᴇ ʙᴏᴛ**\n\n"
    "> ✨ ʜᴀʟᴋᴀ ᴅᴇᴇᴘ ᴀᴜʀ ʟᴏᴜᴅ ᴠᴏɪᴄᴇ ᴘʀᴏᴄᴇssɪɴɢ\n"
    "> 🔐 ᴀᴄᴄᴏᴜɴᴛ ʟᴏɢɪɴ & ꜱᴇꜱꜱɪᴏɴ ᴍᴀɴᴀɢᴇᴍᴇɴᴛ\n"
    "> ⚡ ʀᴇɴᴅᴇʀ + ᴄʀᴏɴ ʀᴇᴀᴅʏ\n\n"
    f"👑 **ᴏᴡɴᴇʀ:** {config.OWNER_USERNAME}\n"
    f"📢 **ᴜᴘᴅᴀᴛᴇ:** [ᴄʟɪᴄᴋ ʜᴇʀᴇ]({config.UPDATE_CHANNEL})\n"
    f"💬 **ꜱᴜᴘᴘᴏʀᴛ:** [ᴄʟɪᴄᴋ ʜᴇʀᴇ]({config.SUPPORT_CHAT})"
)

HELP_MENU_TEXT = (
    "📜 **ʜᴇʟᴘ ᴍᴇɴᴜ**\n\n"
    "> 🔹 `/start` — ꜱᴛᴀʀᴛ ᴍᴇɴᴜ & ʙᴏᴛ ɪɴꜰᴏ\n"
    "> 🔹 `/help` — ᴀʟʟ ᴄᴏᴍᴍᴀɴᴅꜱ ʟɪꜱᴛ\n"
    "> 🔹 `/guide` — ᴄᴏᴍᴘʟᴇᴛᴇ ᴜꜱᴀɢᴇ ɢᴜɪᴅᴇ\n"
    "> 🔹 `/voiceon` — ᴠᴏɪᴄᴇ ᴄʜᴀɴɢᴇʀ ᴏɴ ᴋᴀʀᴇɪɴ\n"
    "> 🔹 `/voiceoff` — ᴠᴏɪᴄᴇ ᴄʜᴀɴɢᴇʀ ᴏꜰꜰ ᴋᴀʀᴇɪɴ\n"
    "> 🔹 `/login` — ᴀᴄᴄᴏᴜɴᴛ ʟᴏɢɪɴ ꜱᴛᴀʀᴛ ᴋᴀʀᴇɪɴ\n"
    "> 🔹 `/accounts` — ʟᴏɢɢᴇᴅ-ɪɴ ᴀᴄᴄᴏᴜɴᴛꜱ ᴅᴇᴋʜᴇɪɴ\n"
    "> 🔹 `/status` — ᴀᴘɴᴀ ꜱᴛᴀᴛᴜꜱ ᴄʜᴇᴄᴋ ᴋᴀʀᴇɪɴ\n"
    "> 🔹 `/logout` — ᴀᴘɴᴀ ꜱᴇꜱꜱɪᴏɴ ʜᴀᴛᴀʏᴇɪɴ"
)

GUIDE_TEXT = (
    "📘 **ᴄᴏᴍᴘʟᴇᴛᴇ ɢᴜɪᴅᴇ**\n\n"
    "> 1️⃣ **ᴠᴏɪᴄᴇ ɴᴏᴛᴇ ʙʜᴇᴊᴇɪɴ:** ᴠᴏɪᴄᴇ ᴄʜᴀɴɢᴇʀ **ᴏɴ** ʜᴏɴᴇ ᴘᴀʀ ʜᴀʀ ᴠᴏɪᴄᴇ ɴᴏᴛᴇ ᴛʜᴏᴅᴀ ᴅᴇᴇᴘ (0.92x) ᴀᴜʀ ᴛʜᴏᴅᴀ ʟᴏᴜᴅ (1.35x) ʜᴏᴋᴀʀ ᴡᴀᴘᴀꜱ ᴍɪʟᴇɢᴀ.\n"
    "> 2️⃣ **ᴏɴ / ᴏꜰꜰ ᴛᴏɢɢʟᴇ:** `/voiceoff` ꜱᴇ ɴᴏʀᴍᴀʟ ꜰᴏʀᴡᴀʀᴅ/ʀᴇᴘʟʏ ᴍᴏᴅᴇ ᴀᴜʀ `/voiceon` ꜱᴇ ᴡᴀᴘᴀꜱ ᴠᴏɪᴄᴇ ꜰɪʟᴛᴇʀ ᴄʜᴀʟᴜ ʜᴏɢᴀ.\n"
    "> 3️⃣ **ᴀᴄᴄᴏᴜɴᴛ ʟᴏɢɪɴ:** `/login` ᴅᴀʙᴀᴇɪɴ, ᴘʜᴏɴᴇ ɴᴜᴍʙᴇʀ (+ᴄᴄ) ʙʜᴇᴊᴇɪɴ, ᴘʜɪʀ ᴏᴛᴘ (ᴀᴜʀ 2ꜰᴀ ʜᴏ ᴛᴏ ᴘᴀꜱꜱᴡᴏʀᴅ) ᴅᴀᴀʟᴇɪɴ.\n"
    "> 4️⃣ **ᴀᴄᴄᴏᴜɴᴛꜱ ʟɪꜱᴛ:** `/accounts` ꜱᴇ ꜱᴀʙʜɪ ʟᴏɢɢᴇᴅ-ɪɴ ᴀᴄᴄᴏᴜɴᴛꜱ ᴋɪ ᴅᴇᴛᴀɪʟꜱ ꜱʜᴏᴡ ʜᴏɴɢɪ.\n"
    "> 5️⃣ **ʀᴇɴᴅᴇʀ + ᴄʀᴏɴ:** ʙᴏᴛ ᴘᴏʀᴛ ᴘᴀʀ ʜᴇᴀʟᴛʜ ʀᴇꜱᴘᴏɴᴅ ᴋᴀʀᴛᴀ ʜᴀɪ; ᴄʀᴏɴ ꜱᴇ `/health` ᴘɪɴɢ ᴋᴀʀᴇɪɴ."
)


def main_buttons():
    return [
        [
            Button.inline("📜 ʜᴇʟᴘ ᴍᴇɴᴜ", data=b"menu_help"),
            Button.inline("📘 ɢᴜɪᴅᴇ", data=b"menu_guide"),
        ],
        [
            Button.inline("🎙️ ᴠᴏɪᴄᴇ ᴏɴ", data=b"voice_on"),
            Button.inline("🔇 ᴠᴏɪᴄᴇ ᴏꜰꜰ", data=b"voice_off"),
        ],
        [
            Button.inline("🔐 ʟᴏɢɪɴ", data=b"start_login"),
            Button.inline("👥 ᴀᴄᴄᴏᴜɴᴛꜱ", data=b"show_accounts"),
        ],
        [
            Button.url("📢 ᴜᴘᴅᴀᴛᴇ", config.UPDATE_CHANNEL),
            Button.url("💬 ꜱᴜᴘᴘᴏʀᴛ", config.SUPPORT_CHAT),
        ],
    ]


bot = TelegramClient("nova_voice_bot_runner", config.API_ID, config.API_HASH)
login_states: dict[int, dict] = {}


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


@bot.on(events.NewMessage(pattern=r"^/voiceon$"))
async def voice_on_cmd(event):
    set_voice_enabled(event.sender_id, True)
    await event.respond("🎙️ **ᴠᴏɪᴄᴇ ᴄʜᴀɴɢᴇʀ ᴏɴ** — ᴀʙ ᴠᴏɪᴄᴇ ɴᴏᴛᴇꜱ ᴅᴇᴇᴘ + ʟᴏᴜᴅ ʜᴏɴɢᴇ.")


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
    await event.respond(
        "📊 **ᴀᴘɴᴀ ꜱᴛᴀᴛᴜꜱ**\n\n"
        f"> 🎙️ ᴠᴏɪᴄᴇ ᴄʜᴀɴɢᴇʀ: **{v_state}**\n"
        f"> 🔐 ᴀᴄᴄᴏᴜɴᴛ: **{l_state}**"
    )


@bot.on(events.NewMessage(pattern=r"^/logout$"))
async def logout_cmd(event):
    uid = str(event.sender_id)
    sessions = load_json(config.SESSIONS_FILE, {})
    login_states.pop(event.sender_id, None)
    if uid in sessions:
        del sessions[uid]
        save_json(config.SESSIONS_FILE, sessions)
        await event.respond("🚪 **ʟᴏɢᴏᴜᴛ ꜱᴜᴄᴄᴇꜱꜱꜰᴜʟ** — ᴀᴘᴋᴀ ꜱᴇꜱꜱɪᴏɴ ʜᴀᴛᴀ ᴅɪʏᴀ ɢᴀʏᴀ ʜᴀɪ.")
    else:
        await event.respond("⚠️ ᴋᴏɪ ꜱᴀᴠᴇᴅ ꜱᴇꜱꜱɪᴏɴ ɴᴀʜɪ ᴍɪʟᴀ.")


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
    elif data == b"voice_on":
        set_voice_enabled(uid, True)
        await event.answer("Voice Changer ON", alert=False)
        await event.respond("🎙️ **ᴠᴏɪᴄᴇ ᴄʜᴀɴɢᴇʀ ᴏɴ** ᴋᴀʀ ᴅɪʏᴀ ɢᴀʏᴀ ʜᴀɪ.")
    elif data == b"voice_off":
        set_voice_enabled(uid, False)
        await event.answer("Voice Changer OFF", alert=False)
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

        in_file = os.path.join(config.TEMP_AUDIO_DIR, f"in_{uid}_{event.id}.ogg")
        out_file = os.path.join(config.TEMP_AUDIO_DIR, f"out_{uid}_{event.id}.ogg")
        try:
            await event.download_media(file=in_file)
            normal_deep_loud_voice(in_file, out_file)
            await event.respond(
                file=out_file,
                voice_note=bool(event.voice),
                caption="🎙️ **ɴᴏᴠᴀ ᴠᴏɪᴄᴇ** (0.92x ᴅᴇᴇᴘ | 1.35x ʟᴏᴜᴅ)",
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
