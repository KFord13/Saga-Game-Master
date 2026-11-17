"""Settings. Override any of these with environment variables (put them in ~/.config/sgm/env)."""
import os
import re
import shutil
import tomllib
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
try:   # one place to change the version: pyproject.toml (the app header, the welcome box and the wiki client read it here)
    VERSION = tomllib.loads((PROJECT_DIR / "pyproject.toml").read_text())["project"]["version"]
except (OSError, KeyError, tomllib.TOMLDecodeError):
    VERSION = "unknown"

# Run `ollama list` and put the exact model name here (or export SGM_MODEL).
MODEL = os.environ.get("SGM_MODEL") or os.environ.get("SAGA_MODEL") or "hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M"
# The "director" does the structured jobs (reading your input, building scenes, auditing).
# By default it is the same model. Two different models on an 8 GB GPU means slow swapping.
DIRECTOR_MODEL = os.environ.get("SGM_DIRECTOR_MODEL") or MODEL
# SGM_DIRECTOR_GPU=off runs a DIFFERENT director model on the CPU only, so it never pushes the narrator out
# of the GPU. Measured slow in Phase 4 (playtests/reports/2026-11-17-models.md): 10.4 s per read against 1.8 s.
DIRECTOR_ON_CPU = os.environ.get("SGM_DIRECTOR_GPU", "on") == "off"
OLLAMA_URL = os.environ.get("SGM_OLLAMA_URL", "http://localhost:11434")
KEEP_ALIVE = os.environ.get("SGM_KEEP_ALIVE", "30m")   # keep the model in VRAM between turns
SEED = int(os.environ["SGM_SEED"]) if os.environ.get("SGM_SEED") else None   # a fixed model seed: the playtests set it

# Context window in tokens. 12288 fits an 8 GB GPU with Wayfarer-12B Q3_K_M once Ollama's flash
# attention and q8_0 KV cache are on (scripts/ollama-tune.sh). Without them, 8192 is safer.
# set_context() below sets it, together with how much of the story the narrator sees.
CTX_RANGE = (2048, 131072)

# Thinking models (like qwen3) are slow and chatty for a narrator.
# This asks Ollama to skip the thinking step. Auto-disabled if the model rejects it.
DISABLE_THINK = os.environ.get("SGM_THINK", "off") == "off"

WORLDS_DIR = Path(os.environ.get("SGM_WORLDS_DIR", PROJECT_DIR / "worlds"))
SAVE_DIR = Path(os.environ.get("SGM_SAVE_DIR", Path.home() / ".local/share/sgm/saves"))
SLOTS = 3

GIST_CHAR_LIMIT = 200                            # a matched card with no room left goes in as its opening sentence


def set_context(n):
    """Set the context size. How much of the story the narrator sees grows with it."""
    global NUM_CTX, BIG_CONTEXT, RECENT_TURNS, CARD_CHAR_BUDGET, PIN_CHAR_LIMIT, JOURNAL_FACTS, STORY_DIGEST_CHARS
    n = int(n)
    if not CTX_RANGE[0] <= n <= CTX_RANGE[1]:
        raise ValueError(f"context must be between {CTX_RANGE[0]} and {CTX_RANGE[1]} tokens")
    NUM_CTX, BIG_CONTEXT = n, n >= 12000
    RECENT_TURNS = 3 if BIG_CONTEXT else 2              # earlier narrations, as a style reference only
    # Story cards get whatever the rest of the prompt (~2,500 tokens on a busy turn) and the reply leave free,
    # at ~3.5 characters a token: 15,750 characters at 8000, 30,750 at 12288. More would not fit: Ollama
    # silently cuts the START of a prompt that is too long, and that is where the narrator's rules are.
    CARD_CHAR_BUDGET = max(1500, int((n - 3500) * 3.5))
    PIN_CHAR_LIMIT = min(1500, CARD_CHAR_BUDGET // 8)   # the place, the people present, your skills: room for personality
    JOURNAL_FACTS = 20 if BIG_CONTEXT else 10           # recent engine-written facts, in full
    STORY_DIGEST_CHARS = 1600 if BIG_CONTEXT else 800   # older facts, condensed day by day


set_context(os.environ.get("SGM_NUM_CTX", "12288"))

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
NOTE_CHARS = 300           # the Author's Note (/note): read by the narrator every turn, so kept short
ESSENTIALS_CHARS = 1500    # Plot Essentials (/essentials): about 350 tokens of the context, every turn

# Debug log: one JSON line per turn, for tuning the narrator with real playtests.
DEBUG = os.environ.get("SGM_DEBUG", "0") == "1"
DEBUG_FILE = Path(os.environ.get("SGM_DEBUG_FILE", Path.home() / ".local/share/sgm/debug.jsonl"))

# ---- changing the model settings while the game runs (the settings menu, /settings) ----
ENV_FILE = Path(os.environ.get("SGM_ENV_FILE", Path.home() / ".config/sgm/env"))
MODEL_NAME = re.compile(r"^[\w.:/@+-]+$")     # what Ollama model names look like; also safe in a shell file


def update(model=None, director=None, num_ctx=None, temperature=None):
    """Apply new model settings now; the next model call uses them. Checks everything before changing
    anything. Returns the models that are no longer used, so the caller can free their GPU memory."""
    global MODEL, DIRECTOR_MODEL
    for m in (model, director):
        if m is not None and not MODEL_NAME.match(m):
            raise ValueError(f"not a model name: {m!r}")
    if temperature is not None and not 0 <= float(temperature) <= 2:
        raise ValueError("temperature must be between 0 and 2")
    if num_ctx is not None:
        set_context(num_ctx)
    if temperature is not None:
        NARRATOR_OPTIONS["temperature"] = float(temperature)
    before, follow = {MODEL, DIRECTOR_MODEL}, DIRECTOR_MODEL == MODEL    # "same as narrator" keeps following
    MODEL = model or MODEL
    DIRECTOR_MODEL = director or (MODEL if follow else DIRECTOR_MODEL)
    return sorted(before - {MODEL, DIRECTOR_MODEL})


def save_settings(path=None):
    """Write the current model settings into ~/.config/sgm/env, so the next start uses them too.
    Only these keys' lines are replaced (commented examples and everything else stay); a copy of the
    old file is kept as env.bak."""
    path = Path(path or ENV_FILE)
    values = {"SGM_MODEL": MODEL, "SGM_DIRECTOR_MODEL": DIRECTOR_MODEL if DIRECTOR_MODEL != MODEL else None,
              "SGM_NUM_CTX": str(NUM_CTX), "SGM_TEMP": str(NARRATOR_OPTIONS["temperature"])}
    lines = path.read_text().splitlines() if path.exists() else ["# SGM settings, loaded every time you start `sgm`."]
    for key, val in values.items():
        at = [i for i, l in enumerate(lines) if re.match(rf"\s*(export\s+)?{key}=", l)]
        if val is None:                                   # same as the narrator: drop the override
            lines = [l for i, l in enumerate(lines) if i not in at]
        elif at:
            lines[at[0]] = f'export {key}="{val}"'
        else:
            lines.append(f'export {key}="{val}"')
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        shutil.copy(path, path.with_name(path.name + ".bak"))
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text("\n".join(lines) + "\n")
    tmp.replace(path)
    return path


# The app (tui.py)
# Colors: "omarchy" follows the active Omarchy theme (SGM's own palette when there is none); "classic"
# always uses SGM's own palette. THEME_FILE is where Omarchy keeps the active theme's colors.
THEME = os.environ.get("SGM_THEME", "omarchy")
THEME_FILE = Path(os.environ.get("SGM_THEME_FILE", Path.home() / ".local/state/omarchy/current/theme/colors.toml"))
TYPEWRITER = os.environ.get("SGM_TYPEWRITER", "on") == "on"
TYPE_SPEED = int(os.environ.get("SGM_TYPE_SPEED", "450"))     # characters per second
