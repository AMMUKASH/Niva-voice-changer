import os

API_ID = int(os.environ.get("API_ID", "33295292"))
API_HASH = os.environ.get("API_HASH", "30b8feaf998eebd94ae1853550fed543")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "9154727422:AAFYD-aZaMNy-vxkSnjSip6D0A1psdmczdg")

BOT_USERNAME = "@Nova_live_vc_bot"
UPDATE_CHANNEL = "https://t.me/NovaBot_Update"
SUPPORT_CHAT = "https://t.me/+C7gu3hgdX3ljNTZh"
OWNER_USERNAME = "@CoderNova"
OWNER_ID = int(os.environ.get("OWNER_ID", "8724182918"))

START_IMG = "https://files.catbox.moe/dyrbu4.jpg"

SAMPLE_RATE = 48000

# 3 strong DSP presets (real aawaz se clearly alag; koi real/AI voice cloning nahi)
DEFAULT_PRESET = "deep_loud"
VOICE_PRESETS = {
    "deep_loud": {
        "label": "ʜᴇᴀᴠʏ ᴅᴇᴇᴘ + ʟᴏᴜᴅ",
        "pitch": 0.62,
        "volume": 1.85,
        "highpass": 55,
        "lowpass": 3200,
        "echo": True,
    },
    "warm_clear": {
        "label": "ꜱʜɪꜰᴛᴇᴅ + ʙʀɪɢʜᴛ",
        "pitch": 1.25,
        "volume": 1.60,
        "highpass": 120,
        "lowpass": 4500,
        "echo": False,
    },
    "soft_deep": {
        "label": "ᴜʟᴛʀᴀ ʙᴀꜱꜱ",
        "pitch": 0.56,
        "volume": 1.75,
        "highpass": 50,
        "lowpass": 2900,
        "echo": True,
    },
}

# VC streaming ke liye audio source
DEFAULT_VC_AUDIO = os.environ.get("DEFAULT_VC_AUDIO", "vc_sample.mp3")

# Local JSON files (bina external database ke)
SESSIONS_FILE = "sessions.json"
SETTINGS_FILE = "settings.json"
TEMP_AUDIO_DIR = "temp_audio"

# Render health check port
PORT = int(os.environ.get("PORT", "8000"))
