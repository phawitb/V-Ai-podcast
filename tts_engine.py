"""
TTS Engine — pipelined synthesis + in-process playback (sounddevice, zero gap).

Queue pipeline:
  enqueue() → _pending_q →[synthesis worker]→ _ready_q →[playback worker]→ audio

Callbacks per sentence:
  on_word(word)       — fires at the word's audio offset (bubble sync)
  on_sentence_end()   — fires when sentence finishes playing (clear bubble)
"""

import asyncio
import os
import platform
import uuid
from typing import Callable, Awaitable

import edge_tts

from config import TTS_TEMP_DIR


class TTSEngine:
    def __init__(self):
        os.makedirs(TTS_TEMP_DIR, exist_ok=True)
        self._pending_q: asyncio.Queue = asyncio.Queue()
        self._ready_q:   asyncio.Queue = asyncio.Queue(maxsize=3)
        self._speaking = False
        self._current_proc: asyncio.subprocess.Process | None = None

    def start(self):
        asyncio.ensure_future(self._synthesis_worker())
        asyncio.ensure_future(self._playback_worker())

    @property
    def is_busy(self) -> bool:
        return (
            self._speaking
            or not self._pending_q.empty()
            or not self._ready_q.empty()
        )

    async def enqueue(
        self,
        text: str,
        voice: str,
        on_word: Callable[[str], Awaitable[None]] | None = None,
        on_sentence_end: Callable[[], Awaitable[None]] | None = None,
    ):
        text = text.strip()
        if text:
            await self._pending_q.put(("speak", text, voice, on_word, on_sentence_end))

    async def enqueue_marker(self, callback: Callable[[], Awaitable[None]]):
        await self._pending_q.put(("marker", callback))

    async def abort(self):
        """Kill current playback immediately and clear all queues."""
        if self._current_proc and self._current_proc.returncode is None:
            try:
                self._current_proc.kill()
            except Exception:
                pass
        self._speaking = False
        await self.clear()

    async def clear(self):
        for q in (self._pending_q, self._ready_q):
            while not q.empty():
                try:
                    q.get_nowait()
                    q.task_done()
                except asyncio.QueueEmpty:
                    break

    async def wait_until_done(self):
        await self._pending_q.join()
        await self._ready_q.join()
        while self._speaking:
            await asyncio.sleep(0.03)

    async def stop(self):
        await self._pending_q.put(("stop",))

    # ── synthesis worker ──────────────────────────────────────────────

    async def _synthesis_worker(self):
        while True:
            item = await self._pending_q.get()
            kind = item[0]

            if kind == "stop":
                await self._ready_q.put(("stop",))
                self._pending_q.task_done()
                break

            elif kind == "marker":
                await self._ready_q.put(item)
                self._pending_q.task_done()

            elif kind == "speak":
                _, text, voice, on_word, on_sentence_end = item
                try:
                    audio_bytes, timings = await self._synthesize(text, voice)
                    await self._ready_q.put(
                        ("ready", audio_bytes, timings, on_word, on_sentence_end)
                    )
                except Exception as e:
                    print(f"[TTS] Synthesis error: {e}")
                finally:
                    self._pending_q.task_done()

    # ── playback worker ───────────────────────────────────────────────

    async def _playback_worker(self):
        while True:
            item = await self._ready_q.get()
            kind = item[0]

            if kind == "stop":
                self._ready_q.task_done()
                break

            elif kind == "marker":
                try:
                    await item[1]()
                except Exception as e:
                    print(f"[TTS] Marker error: {e}")
                finally:
                    self._ready_q.task_done()

            elif kind == "ready":
                _, audio_bytes, timings, on_word, on_sentence_end = item
                self._speaking = True
                tmp_path = os.path.join(TTS_TEMP_DIR, f"{uuid.uuid4()}.mp3")
                try:
                    with open(tmp_path, "wb") as f:
                        f.write(audio_bytes)
                    t0 = asyncio.get_event_loop().time()
                    await asyncio.gather(
                        self._play(tmp_path),
                        self._fire_word_timings(t0, timings, on_word),
                    )
                    if on_sentence_end:
                        await on_sentence_end()
                except Exception as e:
                    print(f"[TTS] Playback error: {e}")
                finally:
                    if os.path.exists(tmp_path):
                        os.unlink(tmp_path)
                    self._speaking = False
                    self._ready_q.task_done()

    # ── helpers ───────────────────────────────────────────────────────

    async def _synthesize(
        self, text: str, voice: str
    ) -> tuple[bytes, list[tuple[float, str]]]:
        audio_bytes = b""
        real_timings: list[tuple[float, str]] = []   # from WordBoundary (if available)
        sentence_duration_ms: float | None = None

        communicate = edge_tts.Communicate(text, voice)
        async for event in communicate.stream():
            if event["type"] == "audio":
                audio_bytes += event["data"]
            elif event["type"] == "WordBoundary":
                # Ideal: voice provides per-word timing
                real_timings.append((event["offset"] / 10_000, event["text"]))
            elif event["type"] == "SentenceBoundary":
                # Fallback: only total duration available
                sentence_duration_ms = event["duration"] / 10_000

        if real_timings:
            return audio_bytes, real_timings

        # Synthesise word timings from sentence duration (even spacing)
        words = text.split()
        if not words:
            return audio_bytes, []

        duration_ms = sentence_duration_ms or (len(words) * 420.0)  # ~420ms/word default
        # Small lead-in offset so first word matches audio start
        lead_ms = 60.0
        usable_ms = max(duration_ms - lead_ms, duration_ms * 0.8)
        timings = [
            (lead_ms + (i / len(words)) * usable_ms, w)
            for i, w in enumerate(words)
        ]
        return audio_bytes, timings

    async def _play(self, file_path: str):
        """Play MP3 via afplay (macOS) — native, clean, no artifacts."""
        system = platform.system()
        if system == "Darwin":
            cmd = ["afplay", file_path]
        elif system == "Windows":
            cmd = ["powershell", "-c",
                   f"(New-Object Media.SoundPlayer '{file_path}').PlaySync()"]
        else:
            cmd = ["mpg123", "-q", file_path]
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        self._current_proc = proc
        await proc.wait()
        self._current_proc = None

    async def _fire_word_timings(
        self,
        t0: float,
        timings: list[tuple[float, str]],
        on_word: Callable[[str], Awaitable[None]] | None,
    ):
        if not on_word or not timings:
            return
        loop = asyncio.get_event_loop()
        for offset_ms, word in timings:
            wait = (t0 + offset_ms / 1000) - loop.time()
            if wait > 0:
                await asyncio.sleep(wait)
            try:
                await on_word(word)
            except Exception:
                pass
