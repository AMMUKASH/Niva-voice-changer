import os
from telethon import TelegramClient
from telethon.sessions import StringSession

try:
    from pytgcalls import PyTgCalls
    from pytgcalls.types import AudioQuality, MediaStream

    PYTGCALLS_AVAILABLE = True
    PYTGCALLS_IMPORT_ERROR = None
except Exception as exc:
    PyTgCalls = None
    AudioQuality = None
    MediaStream = None
    PYTGCALLS_AVAILABLE = False
    PYTGCALLS_IMPORT_ERROR = exc

import config

os.makedirs(config.TEMP_AUDIO_DIR, exist_ok=True)


class VCManager:
    def __init__(self):
        # uid -> {"client": TelegramClient, "calls": PyTgCalls, "chats": dict[int, str | None]}
        self.sessions_runtime: dict[int, dict] = {}

    def _ensure_pytgcalls(self):
        if not PYTGCALLS_AVAILABLE:
            raise RuntimeError(
                f"pytgcalls available nahi hai ({PYTGCALLS_IMPORT_ERROR}). "
                "VC streaming ke liye py-tgcalls aur build tools install karein."
            )

    async def get_or_start_caller(self, uid: int, session_string: str):
        self._ensure_pytgcalls()

        if uid in self.sessions_runtime:
            return self.sessions_runtime[uid]

        user_client = TelegramClient(StringSession(session_string), config.API_ID, config.API_HASH)
        await user_client.start()

        calls = PyTgCalls(user_client)
        await calls.start()

        entry = {
            "client": user_client,
            "calls": calls,
            "chats": {},
        }
        self.sessions_runtime[uid] = entry
        return entry

    async def join_and_stream(self, uid: int, session_string: str, chat_id: int, audio_source: str):
        entry = await self.get_or_start_caller(uid, session_string)
        calls = entry["calls"]

        old_file = entry["chats"].get(chat_id)
        if old_file and old_file != audio_source and os.path.exists(old_file):
            try:
                os.remove(old_file)
            except Exception:
                pass

        stream = MediaStream(
            audio_source,
            audio_parameters=AudioQuality.HIGH,
            video_flags=MediaStream.Flags.IGNORE,
        )
        await calls.play(chat_id, stream)
        entry["chats"][chat_id] = audio_source

    async def start_live_stream(self, uid: int, session_string: str, chat_id: int, live_source: str):
        entry = await self.get_or_start_caller(uid, session_string)
        calls = entry["calls"]

        old_file = entry["chats"].get(chat_id)
        if old_file and os.path.exists(old_file):
            try:
                os.remove(old_file)
            except Exception:
                pass

        stream = MediaStream(
            live_source,
            audio_parameters=AudioQuality.HIGH,
            video_flags=MediaStream.Flags.IGNORE,
        )
        await calls.play(chat_id, stream)
        entry["chats"][chat_id] = None

    async def leave_vc(self, uid: int, chat_id: int) -> bool:
        entry = self.sessions_runtime.get(uid)
        if not entry:
            return False

        calls = entry["calls"]
        try:
            await calls.leave_call(chat_id)
        except Exception:
            pass

        stream_file = entry["chats"].pop(chat_id, None)
        if stream_file and os.path.exists(stream_file):
            try:
                os.remove(stream_file)
            except Exception:
                pass
        return True

    async def stop_user(self, uid: int):
        entry = self.sessions_runtime.pop(uid, None)
        if not entry:
            return
        for cid in list(entry["chats"].keys()):
            await self.leave_vc(uid, cid)
        try:
            await entry["client"].disconnect()
        except Exception:
            pass


vc_manager = VCManager()
