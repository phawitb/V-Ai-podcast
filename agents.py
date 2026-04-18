"""LLM Agent with streaming support via Ollama."""

import asyncio
from typing import AsyncGenerator
import ollama
from settings_manager import settings


class Agent:
    """A podcast host agent backed by a streaming LLM."""

    def __init__(self, name: str, gender: str, voice: str, system_prompt: str):
        self.name = name
        self.gender = gender
        self.voice = voice
        self.system_prompt = system_prompt
        self._client = ollama.AsyncClient(host=settings.llm_host)

    async def stream(self, history: list[dict]) -> AsyncGenerator[str, None]:
        """Stream the agent's response given conversation history."""
        messages = [{"role": "system", "content": self.system_prompt}] + history

        async for part in await self._client.chat(
            model=settings.llm_model,
            messages=messages,
            stream=True,
        ):
            token = part["message"]["content"]
            if token:
                yield token
