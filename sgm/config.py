"""Settings. Override any of these with environment variables (put them in ~/.config/sgm/env)."""
import os
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
VERSION = "0.6.0"

# Run `ollama list` and put the exact model name here (or export SGM_MODEL).
MODEL = os.environ.get("SGM_MODEL") or os.environ.get("SAGA_MODEL") or "qwen3:8b"
# The "director" does the structured jobs (reading your input, building scenes, auditing).
# By default it is the same model. Two different models on an 8 GB GPU means slow swapping.
DIRECTOR_MODEL = os.environ.get("SGM_DIRECTOR_MODEL") or MODEL
OLLAMA_URL = os.environ.get("SGM_OLLAMA_URL", "http://localhost:11434")
KEEP_ALIVE = os.environ.get("SGM_KEEP_ALIVE", "30m")   # keep the model in VRAM between turns

# Context window in tokens. 12288 fits an 8 GB GPU with Wayfarer-12B Q3_K_M once Ollama's flash
# attention and q8_0 KV cache are on (scripts/ollama-tune.sh). Without them, 8192 is safer.
NUM_CTX = int(os.environ.get("SGM_NUM_CTX", "12288"))
BIG_CONTEXT = NUM_CTX >= 12000

# Thinking models (like qwen3) are slow and chatty for a narrator.
# This asks Ollama to skip the thinking step. Auto-disabled if the model rejects it.
DISABLE_THINK = os.environ.get("SGM_THINK", "off") == "off"

WORLDS_DIR = Path(os.environ.get("SGM_WORLDS_DIR", PROJECT_DIR / "worlds"))
SAVE_DIR = Path(os.environ.get("SGM_SAVE_DIR", Path.home() / ".local/share/sgm/saves"))
SLOTS = 3

# How much of the story the narrator sees. These grow automatically with a bigger context.
RECENT_TURNS = 3 if BIG_CONTEXT else 2          # earlier narrations, as a style reference only
CARD_CHAR_BUDGET = 8000 if BIG_CONTEXT else 5000  # story cards injected per turn
PIN_CHAR_LIMIT = 600                             # cards for the place and people present are trimmed to this
JOURNAL_FACTS = 20 if BIG_CONTEXT else 10        # recent engine-written facts, in full
STORY_DIGEST_CHARS = 1600 if BIG_CONTEXT else 800  # older facts, condensed day by day

# Online research
ONLINE_LOOKUP = os.environ.get("SGM_ONLINE", "on") == "on"   # look up unknown places mid-game
WIKI_DELAY = float(os.environ.get("SGM_WIKI_DELAY", "1.0"))  # seconds between wiki requests
WIKI_TIMEOUT = float(os.environ.get("SGM_WIKI_TIMEOUT", "12"))
WIKI_MAX_CHARS = 9000     # how much of a wiki page the model gets to read
USER_AGENT = f"SGM-SagaGameMaster/{VERSION} (personal local project)"

# Narrator sampling. These are the settings Latitude recommends for Wayfarer / Muse (Mistral Nemo
# models are sensitive to high temperature). Fine for most other models too.
NARRATOR_OPTIONS = {
    "temperature": float(os.environ.get("SGM_TEMP", "0.8")),
    "repeat_penalty": 1.05,
    "min_p": 0.025,
}

# Hallucination control.
#   rules  : fast, no model call. Catches invented names, invented objects (swords, potions...),
#            sudden events and time skips, and deletes just the offending sentences (default)
#   strict : rules, plus a second model call that judges the narration (slow, and a 12B roleplay
#            model is a jumpy judge, so expect false alarms)
#   names  : only the invented-name check
#   off    : no checking, narration streams live
AUDIT = os.environ.get("SGM_AUDIT", "rules")
AUDIT_RETRIES = 2          # rewrites allowed before deleting bad sentences or falling back to plain text
MAX_ACTIVE_QUESTS = 3

# Debug log: one JSON line per turn, for tuning the narrator with real playtests.
DEBUG = os.environ.get("SGM_DEBUG", "0") == "1"
DEBUG_FILE = Path(os.environ.get("SGM_DEBUG_FILE", Path.home() / ".local/share/sgm/debug.jsonl"))

# The app (tui.py)
TYPEWRITER = os.environ.get("SGM_TYPEWRITER", "on") == "on"
TYPE_SPEED = int(os.environ.get("SGM_TYPE_SPEED", "450"))     # characters per second
