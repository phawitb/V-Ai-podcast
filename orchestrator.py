"""Turn-based orchestrator — no gap between speakers, word-boundary sync."""

import asyncio
import re
from typing import Callable, Awaitable

from agents import Agent
from tts_engine import TTSEngine
from settings_manager import settings

_SENTENCE_END = re.compile(r'(?<=[.!?])\s+')


def _split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_END.split(text) if s.strip()]


class Orchestrator:
    def __init__(
        self,
        tts: TTSEngine,
        broadcast: Callable[[dict], Awaitable[None]],
    ):
        self._tts = tts
        self._broadcast = broadcast

        self._agents: list[Agent] = self._build_agents()
        self._speaker_idx = 0
        self._history: list[dict] = []
        self._running = False
        self._paused = False
        self._waiting_for_topic = True

        self._interrupt_event = asyncio.Event()
        self._interrupt_msg: str | None = None

        self._current_speaker_name: str | None = None

    # ── public ────────────────────────────────────────────────────────

    def _language_instruction(self) -> str:
        lang = settings.podcast_language
        if lang == "th":
            return "คุณต้องพูดเป็นภาษาไทยเสมอ ห้ามใช้ภาษาอังกฤษ\n\n"
        return ""

    def _build_agents(self) -> list[Agent]:
        lang_instr = self._language_instruction()
        return [
            Agent(settings.alex_name, "male",   settings.male_voice,   lang_instr + settings.alex_system_prompt),
            Agent(settings.sara_name, "female", settings.female_voice, lang_instr + settings.sara_system_prompt),
        ]

    def apply_settings(self):
        """Reload agents from settings (takes effect after current turn)."""
        self._agents = self._build_agents()

    def interrupt(self, message: str):
        self._interrupt_msg = message
        self._waiting_for_topic = False
        self._interrupt_event.set()

    def pause(self):  self._paused = True
    def resume(self): self._paused = False

    async def restart(self):
        """Hard reset: stop TTS, wipe history, go back to waiting for topic."""
        await self._tts.clear()
        if self._current_speaker_name:
            await self._broadcast({
                "type": "speaker_end",
                "speaker": self._current_speaker_name,
            })
            self._current_speaker_name = None
        self._history = []
        self._speaker_idx = 0
        self._paused = False
        self._interrupt_event.clear()
        self._waiting_for_topic = True

    async def run(self):
        self._running = True
        first_turn = True

        while self._running:
            # Wait for first topic
            while self._waiting_for_topic:
                await asyncio.sleep(0.2)

            # Wait while paused
            while self._paused:
                await asyncio.sleep(0.2)

            # ── Handle interrupt ──────────────────────────────────────
            if self._interrupt_event.is_set():
                self._interrupt_event.clear()
                msg = self._interrupt_msg or ""
                self._interrupt_msg = None

                # Abort TTS immediately (kills current playback + clears all queues)
                await self._tts.abort()
                if self._current_speaker_name:
                    await self._broadcast({
                        "type": "speaker_end",
                        "speaker": self._current_speaker_name,
                    })
                    self._current_speaker_name = None

                # Hard-reset history, start fresh with new topic
                self._history = [{
                    "role": "user",
                    "content": (
                        f"New topic: {msg}. "
                        f"{settings.alex_name}, briefly introduce this new topic "
                        f"(e.g. 'Let's talk about...', 'Switching gears...', or similar) "
                        f"then dive right in. Keep it natural and to the point."
                    ),
                }]
                self._speaker_idx = 0
                first_turn = True

                await self._broadcast({"type": "interrupt_ack", "message": msg})

            agent     = self._agents[self._speaker_idx]
            next_idx  = 1 - self._speaker_idx
            next_agent = self._agents[next_idx]

            # ── Emit speaker_start for current agent ──────────────────
            # (first speaker: before LLM starts; subsequent: emitted via marker)
            if first_turn:
                self._current_speaker_name = agent.name
                await self._broadcast({
                    "type": "speaker_start",
                    "speaker": agent.name,
                    "gender": agent.gender,
                })
                first_turn = False

            # ── Stream LLM → TTS queue + chat tokens ─────────────────
            response = await self._stream_turn(agent)

            # ── If interrupted mid-turn, skip the rest and let the loop
            #    handle the interrupt at the top (avoids stale marker/history)
            if self._interrupt_event.is_set():
                continue

            # ── Add completed response to history ─────────────────────
            if len(self._history) > 20:
                self._history = self._history[-20:]
            self._history.append({
                "role": "user",
                "content": f"{agent.name} just said: \"{response}\"",
            })

            # ── Switch speaker ────────────────────────────────────────
            self._speaker_idx = next_idx

            # ── Enqueue transition marker ─────────────────────────────
            # Fires in TTS sequence: speaker_end for current, speaker_start for next.
            # Next agent's sentences will already be enqueuing concurrently.
            async def _transition(a=agent, na=next_agent):
                self._current_speaker_name = na.name
                await self._broadcast({"type": "speaker_end",   "speaker": a.name})
                await self._broadcast({"type": "speaker_start", "speaker": na.name,
                                       "gender": na.gender})

            await self._tts.enqueue_marker(_transition)

            # ── No wait — loop back immediately to generate next speaker ──
            # Their sentences queue up behind the marker → zero gap.

    async def stop(self):
        self._running = False

    # ── internal ──────────────────────────────────────────────────────

    async def _stream_turn(self, agent: Agent) -> str:
        """Stream LLM tokens → TTS (with word-boundary callbacks) + chat broadcast."""
        full_text = ""
        buffer = ""

        async for token in agent.stream(self._history):
            if self._interrupt_event.is_set():
                break

            full_text += token
            buffer    += token

            # Send token only to chat feed (bubble is driven by word boundaries)
            await self._broadcast({
                "type": "token",
                "speaker": agent.name,
                "text": token,
            })

            if self._interrupt_event.is_set():
                break

            sentences = _split_sentences(buffer)
            if len(sentences) > 1:
                for sentence in sentences[:-1]:
                    await self._tts.enqueue(
                        sentence, agent.voice,
                        on_word=self._make_word_cb(agent.name),
                        on_sentence_end=self._make_sentence_end_cb(agent.name),
                    )
                buffer = sentences[-1]

        if buffer.strip() and not self._interrupt_event.is_set():
            await self._tts.enqueue(
                buffer.strip(), agent.voice,
                on_word=self._make_word_cb(agent.name),
                on_sentence_end=self._make_sentence_end_cb(agent.name),
            )

        return full_text

    def _make_word_cb(self, speaker: str):
        async def on_word(word: str):
            await self._broadcast({
                "type": "word_boundary",
                "speaker": speaker,
                "word": word,
            })
        return on_word

    def _make_sentence_end_cb(self, speaker: str):
        async def on_sentence_end():
            await self._broadcast({
                "type": "sentence_end",
                "speaker": speaker,
            })
        return on_sentence_end
