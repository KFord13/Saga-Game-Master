# SGM (Saga GameMaster)

A local text-adventure engine for anime worlds (first world: Tensura). Python code owns ALL game truth.
The language model (Ollama) only turns the player's text into one JSON action and writes prose about a
result the engine already decided. It never decides what exists or what happened.

## Run and test
- `uv sync`, then `uv run python -m sgm` (app) or `uv run python -m sgm --plain`.
- `uv run python -m unittest discover -s tests -b` must pass before any change is finished. Tests are
  fully offline. The `Mock` class in tests/test_sgm.py stands in for the model; test_tui.py drives the
  app headlessly with Textual's run_test.
- Machine: Omarchy (Arch, Hyprland), RTX 5070 laptop GPU, 8 GB VRAM. Model: Wayfarer-12B Q3_K_M via
  Ollama, ~31 tokens/s. Context 12288 (needs flash attention + q8_0 KV cache, scripts/ollama-tune.sh).

## Architecture (do not break these)
- engine.py: parse_action -> resolve (dice, state) -> narrate -> audit -> save. Unsupported actions are
  refused in resolve() BEFORE the narrator is asked anything. Loot, EP growth (award_xp), the world moving
  on (absence_events + new_scene), and the debug record all live here. Advisor skills (world.json
  `advisor_skills`): their words are written by the engine (advisor_speech), never by the narrator.
  NPC thoughts: the engine picks the thinker (Result.thinker); npc_thought words it in a small separate
  call and audits it. Companions (state["party"], world.json `party`) are re-added to every new scene.
- tracker.py: inventory, quests, journal, places, story digest, name matching.
- scene.py: generated once on arrival and saved. Hidden items never appear in narrator prompts.
- audit.py: sentence-level rules (names, objects, sudden events, time skips, absent canon characters
  acting) plus the third-person style check (index -2: rewrite, never delete).
- config.py: update() and save_settings() change the model settings live (settings panel, /settings).
- llm.py: every call streams; JSON reading stops at the first complete object; token and time caps;
  progress and perf reported through ui.progress / ui.perf.
- ui.py: plain-terminal output, with a backend hook the app replaces.
- tui.py: the Textual app. The game runs unchanged in a thread; stdout/stdin are redirected. Display
  goes through one ordered queue (typewriter, dice animation). Autocomplete reads the scene from the
  status-bar call.
- db.py: one SQLite file per slot, a full state snapshot per turn (undo/retry).
- worlds/<id>/world.json (rules) and cards.json (story cards) are user data. Features must be driven by
  world.json settings, never hardcoded to Tensura.

## Rules for working in this repo
- Never overwrite worlds/*/cards.json, wiki_cache/, proposals.json or saves (~/.local/share/sgm/saves)
  without a backup.
- Every behavior change needs a test. Never let model output change game state without validation.
- Ask before deleting files, rewriting git history, or running destructive commands.
- Do not use em dashes in anything written for the user.
