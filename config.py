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

# Single normal preset: thodi si bhari (0.92x pitch) + thodi si loud (1.35x volume)
SAMPLE_RATE = 48000
PITCH_FACTOR = 0.92
VOLUME_FACTOR = 1.35

# Local JSON files (bina external database ke)
SESSIONS_FILE = "sessions.json"
SETTINGS_FILE = "settings.json"
TEMP_AUDIO_DIR = "temp_audio"

# Render health check port
PORT = int(os.environ.get("PORT", "8000"))
