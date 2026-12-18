"""Live Telegram group voice-chat streaming for MATIN MUSIC.
Requires an authorized user session; the Bot API token cannot join group calls.
"""
from __future__ import annotations
import asyncio, logging, os, shutil, tempfile
from pathlib import Path
log = logging.getLogger("matinmusic.voice")
class VoicePlayer:
    def __init__(self):
        self.api_id=os.getenv("API_ID","").strip(); self.api_hash=os.getenv("API_HASH","").strip()
        self.session=os.getenv("VOICE_SESSION_STRING","").strip()
        self.client=None; self.calls=None; self.ready=False; self._lock=asyncio.Lock(); self._files={}; self._ffmpeg_dir=None
    async def start(self):
        if not (self.api_id and self.api_hash and self.session):
            log.warning("Voice disabled: API_ID, API_HASH and VOICE_SESSION_STRING are required"); return
        try:
            import imageio_ffmpeg
            ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
            self._ffmpeg_dir = tempfile.mkdtemp(prefix="matin-ffmpeg-")
            os.symlink(ffmpeg_exe, os.path.join(self._ffmpeg_dir, "ffmpeg"))
            os.environ["PATH"] = self._ffmpeg_dir + os.pathsep + os.environ.get("PATH", "")
        except Exception:
            log.warning("Bundled FFmpeg could not be located")
        if not shutil.which("ffmpeg"):
            log.warning("Voice disabled: FFmpeg executable not found on PATH"); return
        from pyrogram import Client
        from pytgcalls import PyTgCalls
        self.client=Client("matin_voice_player",api_id=int(self.api_id),api_hash=self.api_hash,session_string=self.session,no_updates=True)
        await self.client.start(); self.calls=PyTgCalls(self.client); await self.calls.start(); self.ready=True
        log.info("MTProto voice player connected")
    async def play_file_id(self,bot,chat_id,file_id):
        if not self.ready: raise RuntimeError("Voice player is not initialized")
        from pytgcalls.types import AudioPiped
        async with self._lock:
            tg_file=await bot.get_file(file_id); suffix=Path(tg_file.file_path or "").suffix or ".audio"
            fd,path=tempfile.mkstemp(prefix=f"matin-{chat_id}-",suffix=suffix); os.close(fd)
            try:
                await tg_file.download_to_drive(custom_path=path); await self.calls.play(chat_id,AudioPiped(path))
            except Exception:
                try: os.unlink(path)
                except OSError: pass
                raise
            old=self._files.pop(chat_id,None); self._files[chat_id]=path
            if old and old!=path:
                try: os.unlink(old)
                except OSError: pass
    async def leave(self,chat_id):
        if self.calls:
            try: await self.calls.leave_call(chat_id)
            except Exception as exc: log.debug("leave_call(%s): %s",chat_id,exc)
        old=self._files.pop(chat_id,None)
        if old:
            try: os.unlink(old)
            except OSError: pass
    async def stop(self):
        self.ready=False
        for chat_id in list(self._files):
            try: await self.leave(chat_id)
            except Exception: log.exception("Voice cleanup failed for %s",chat_id)
        if self.calls:
            try: await self.calls.stop()
            except Exception: log.exception("PyTgCalls shutdown failed")
        if self.client:
            try: await self.client.stop()
            except Exception: log.exception("Pyrogram shutdown failed")
        if self._ffmpeg_dir:
            shutil.rmtree(self._ffmpeg_dir, ignore_errors=True)
            self._ffmpeg_dir=None
