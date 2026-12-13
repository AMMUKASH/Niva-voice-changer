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

# Volume scale: 0 se 1000 (100 = 1.0x normal, 1000 = 10.0x full loud)
MIN_VOLUME = 0
MAX_VOLUME = 1000
DEFAULT_VOLUME_LEVEL = 600

# 3 bhari (real/deep) DSP presets — bina echo aur full loud boost ke saath
DEFAULT_PRESET = "deep_loud"
VOICE_PRESETS = {
    "deep_loud": {
        "label": "ʀᴇᴀʟ ʙʜᴀʀɪ (ᴅᴇᴇᴘ)",
        "pitch": 0.80,
        "volume": 2.20,
        "highpass": 65,
        "lowpass": 3400,
        "bass_gain": 6.0,
        "echo": False,
    },
    "warm_clear": {
        "label": "ᴄʟᴇᴀʀ ʙᴀʀɪᴛᴏɴᴇ",
        "pitch": 0.86,
        "volume": 2.00,
        "highpass": 75,
        "lowpass": 3600,
        "bass_gain": 4.5,
        "echo": False,
    },
    "soft_deep": {
        "label": "ʜᴇᴀᴠʏ ᴄʜᴇꜱᴛ ᴠᴏɪᴄᴇ",
        "pitch": 0.76,
        "volume": 2.30,
        "highpass": 60,
        "lowpass": 3200,
        "bass_gain": 7.0,
        "echo": False,
    },
}

# VC streaming ke liye audio source
DEFAULT_VC_AUDIO = os.environ.get("DEFAULT_VC_AUDIO", "vc_sample.mp3")

# Local JSON files & temp directory
SESSIONS_FILE = "sessions.json"
SETTINGS_FILE = "settings.json"
TEMP_AUDIO_DIR = "temp_audio"

# Render health check port
PORT = int(os.environ.get("PORT", "8000"))
