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

# 3 noticeable normal DSP presets (koi real/AI voice nahi, sirf ffmpeg audio filters)
DEFAULT_PRESET = "deep_loud"
VOICE_PRESETS = {
    "deep_loud": {
        "label": "ᴅᴇᴇᴘ + ʟᴏᴜᴅ",
        "pitch": 0.84,
        "volume": 1.65,
        "highpass": 70,
        "lowpass": 3800,
    },
    "warm_clear": {
        "label": "ᴡᴀʀᴍ + ᴄʟᴇᴀʀ",
        "pitch": 0.90,
        "volume": 1.50,
        "highpass": 90,
        "lowpass": 3500,
    },
    "soft_deep": {
        "label": "ꜱᴏꜰᴛ ᴅᴇᴇᴘ",
        "pitch": 0.78,
        "volume": 1.55,
        "highpass": 60,
        "lowpass": 3600,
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
