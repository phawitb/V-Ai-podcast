"""
Dynamic settings manager.
Loads from settings.json (user overrides) on top of config.py defaults.
Changes apply to the running system without restart.
"""

import json
import os
from typing import Any

import config as _defaults

_SETTINGS_FILE = os.path.join(os.path.dirname(__file__), "settings.json")


class SettingsManager:
    def __init__(self):
        self._data: dict[str, Any] = {}
        self._load()

    # ── persistence ───────────────────────────────────────────

    def _load(self):
        if os.path.exists(_SETTINGS_FILE):
            try:
                with open(_SETTINGS_FILE, "r") as f:
                    self._data = json.load(f)
            except Exception as e:
                print(f"[Settings] Failed to load settings.json: {e}")

    def save(self, new_data: dict):
        self._data.update(new_data)
        with open(_SETTINGS_FILE, "w") as f:
            json.dump(self._data, f, indent=2, ensure_ascii=False)

    # ── accessors (fallback to config.py defaults) ────────────

    def get(self, key: str, default=None):
        return self._data.get(key, default)

    @property
    def llm_model(self) -> str:
        return self._data.get("llm_model", _defaults.LLM_MODEL)

    @property
    def llm_host(self) -> str:
        return self._data.get("llm_host", _defaults.LLM_HOST)

    @property
    def male_voice(self) -> str:
        return self._data.get("male_voice", _defaults.MALE_VOICE)

    @property
    def female_voice(self) -> str:
        return self._data.get("female_voice", _defaults.FEMALE_VOICE)

    @property
    def alex_name(self) -> str:
        return self._data.get("alex_name", _defaults.ALEX_NAME)

    @property
    def sara_name(self) -> str:
        return self._data.get("sara_name", _defaults.SARA_NAME)

    @property
    def alex_system_prompt(self) -> str:
        return self._data.get("alex_system_prompt", _defaults.ALEX_SYSTEM_PROMPT)

    @property
    def sara_system_prompt(self) -> str:
        return self._data.get("sara_system_prompt", _defaults.SARA_SYSTEM_PROMPT)

    @property
    def initial_topic(self) -> str:
        return self._data.get("initial_topic", _defaults.INITIAL_TOPIC)

    @property
    def bubble_max_chars(self) -> int:
        return int(self._data.get("bubble_max_chars", _defaults.BUBBLE_MAX_CHARS))

    @property
    def podcast_language(self) -> str:
        return self._data.get("podcast_language", _defaults.PODCAST_LANGUAGE)

    def to_dict(self) -> dict:
        return {
            "llm_model":          self.llm_model,
            "llm_host":           self.llm_host,
            "male_voice":         self.male_voice,
            "female_voice":       self.female_voice,
            "alex_name":          self.alex_name,
            "sara_name":          self.sara_name,
            "alex_system_prompt": self.alex_system_prompt,
            "sara_system_prompt": self.sara_system_prompt,
            "initial_topic":      self.initial_topic,
            "bubble_max_chars":   self.bubble_max_chars,
            "podcast_language":   self.podcast_language,
        }


# Singleton
settings = SettingsManager()
