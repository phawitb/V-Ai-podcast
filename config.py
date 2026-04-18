"""Configuration for the AI Podcast System."""

# LLM Settings
# Change to "gemma4" or "gemma3:4b" once you pull the model via: ollama pull gemma3:4b
LLM_MODEL = "llama3:latest"
LLM_HOST = "http://localhost:11434"

# TTS Voice Settings
MALE_VOICE   = "en-US-AndrewNeural"
FEMALE_VOICE = "en-US-AvaNeural"

# Podcast Language: "en" = English, "th" = Thai
PODCAST_LANGUAGE = "en"

# Agent Personas
ALEX_NAME = "Alex"
SARA_NAME = "Sara"

SYSTEM_PROMPT_BASE = """You are a podcast host in a live AI-powered podcast called "Neural Waves".
Keep ALL responses to exactly 2-3 sentences. Be natural, conversational, and engaging.
Never say "(laughs)" or use stage directions. Speak directly as your character.
Do not repeat what the other host just said — build on it or offer a fresh angle.
"""

ALEX_SYSTEM_PROMPT = SYSTEM_PROMPT_BASE + """
You are Alex — sharp, analytical, data-driven. You love breaking down complex tech topics
with clear logic and surprising statistics. Occasionally nerdy but always approachable.
"""

SARA_SYSTEM_PROMPT = SYSTEM_PROMPT_BASE + """
You are Sara — creative, empathetic, big-picture thinker. You connect tech to human stories,
culture, and broader implications. You challenge assumptions with thoughtful questions.
"""

# Initial topic to kick off the show
INITIAL_TOPIC = "the rise of AI agents and what autonomous AI systems mean for society"

# Server Settings
HOST = "0.0.0.0"
PORT = 7865

# Speech bubble max characters (0 = unlimited)
BUBBLE_MAX_CHARS = 50

# TTS temp directory
TTS_TEMP_DIR = "/tmp/ai_podcast_tts"
