import os
from telethon import TelegramClient
from telethon.sessions import StringSession
from pytgcalls import PyTgCalls
from pytgcalls.types import MediaStream, AudioQuality

import config

os.makedirs(config.TEMP_AUDIO_DIR, exist_ok=True)


class VCManager:
    def __init__(self):
        # uid -> {"client": TelegramClient, "calls": PyTgCalls, "chats": dict[int, str]}
        self.sessions_runtime: dict[int, dict] = {}

    async def get_or_start_caller(self, uid: int, session_string: str):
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
        calls: PyTgCalls = entry["calls"]

        # Purani file ho to hata dein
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

    async def leave_vc(self, uid: int, chat_id: int) -> bool:
        entry = self.sessions_runtime.get(uid)
        if not entry:
            return False

        calls: PyTgCalls = entry["calls"]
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
