# SGM (Saga GameMaster)

A local text-adventure engine for anime worlds (first world: Tensura). Python code owns ALL game truth.
The language model (Ollama) only turns the player's text into one JSON action and writes prose about a
result the engine already decided. It never decides what exists or what happened.

## Run and test
- `uv sync`, then `uv run python -m sgm` (app) or `uv run python -m sgm --plain`.
- `uv run python -m unittest discover -s tests -b` must pass before any change is finished. Tests are
  fully offline. The `Mock` class in tests/test_sgm.py stands in for the model; test_tui.py drives the
  app headlessly with Textual's run_test. The suite takes about 45 seconds.
- One test: `uv run python -m unittest -b tests.test_sgm.StrictGameTests.test_name`. By name:
  `uv run python -m unittest discover -s tests -b -k naming`.
- Each test file copies worlds/ to a temp folder and points SGM_WORLDS_DIR and SGM_SAVE_DIR there before
  importing sgm, so tests never touch the real world packs or saves. A new test file needs the same lines.
- `uv run python -m sgm` does NOT load ~/.config/sgm/env; only the `sgm` launcher does (scripts/install.sh
  writes it to ~/.local/bin). Without it the model settings are config.py's defaults.
- Real model: `sgm playtest --quick` (about 2 minutes), `sgm playtest` (about 20 minutes: a long job, ask
  first), `sgm playtest 5 6 --model M`. These need Ollama running.
- Machine: Omarchy (Arch, Hyprland), RTX 5070 laptop GPU, 8 GB VRAM. Model: Wayfarer-12B Q3_K_M via
  Ollama, ~31 tokens/s. Context 12288 (needs flash attention + q8_0 KV cache, scripts/ollama-tune.sh).

## Architecture (do not break these)
- engine/ (a package; `from sgm import engine` still gives every name): base.py (constants, Result, the
  player's spoken line), prompts.py (what the model is told, the JSON shapes), progression.py (XP, EP,
  evolutions, souls), combat.py (foes, gear, strike, loot, party), social.py (naming, quests), advisors.py,
  world_sim.py (absence events, new scenes, encounters, map_place), actions.py (read_action, resolve), narration.py
  (build_prompt, narrate, npc_thought), turn.py (run_turn, take_turn, begin). A file may only import from
  the files before it in that list. tests/golden_engine.json records what the engine decides in every
  playtest scenario; a refactor must leave it untouched (SGM_UPDATE_GOLDEN=1 records it again).
  The flow: parse_action -> resolve (dice, state) -> narrate -> audit -> save. Unsupported actions are
  refused in resolve() BEFORE the narrator is asked anything. resolve() does what every action shares (the
  skill check, the clock, hostiles striking, the thought) and hands the action itself to do_<kind> through
  actions.ACTIONS: a handler gets the turn (t, a SimpleNamespace; it writes back t.minutes, t.kind,
  t.thinker, t.defending, t.name) and returns None, or the refusal text. read_action() corrects the director in code:
  a question to an advisor skill is insight; a fragment (every word part of a name here) is unclear unless
  its kind is STANDALONE; "other" with nothing named and a question is unclear. ACTION_SCHEMA has no
  free-text field on purpose (the director wrote stories into one: slow, and reads ran out of tokens).
  The player's quoted words are engine-written (player_said: You say, "..."), printed before the narration
  and saved with it; the narrator gets them as PLAYER SAID. Talk with no target goes to scene["talking_to"],
  else the only person here, else "say it to whom?" (refused), or aloud when nobody is here. The narrator's
  style reference strips everything engine-written (ENGINE_WRITTEN), or it copies it.
- World map: world.json `geography` (places: region, neighbors with hours on foot; each route written once,
  read both ways). world.map_name and world.travel_hours (shortest route, None off the map or with no road);
  world_sim.map_place also knows a part of a town (tracker.place()["within"], set when you walk in through
  an exit to somewhere off the map). do_travel takes the map's hours when both ends are known and differ,
  else 30 minutes (exit) or 240 (a place by name), as before. A world without the key travels as before.
- The world clock (world_sim.absence_events): each whole day away from a place rolls its own dice,
  random.Random(f"{world_seed}:{place}:{day}") (one more per threat, with its name), never the turn's dice, so
  /retry and late reckoning give the same history. A day you spend any part of at the place has no event.
  state["world_seed"]: new games set it (main.new_game); take_turn derives it for older saves (crc32 of
  kv "state0"). world.json `threats` (name, power, home region, targets or the home region's places,
  per_day), `factions` (places, defense), geography place `defense` (wins over the faction), and
  `attack_outcomes` (repelled / damaged / overrun: text with {threat}, scars, mood, dead range,
  npc_leave_chance, ambient). world_sim.defense, targets, attack (d20 + 5 per tier over the defense: <11
  repelled, <20 damaged, else overrun). Threats roll from day 0 on a first visit ("Before you came"); the old
  `world_events` table only where you have been, capped as before. Every event goes to state["chronicle"]
  ({day, place, text, dead}). An event's `ambient` replaces the scene's background life while its mood lasts
  (7 days from the event, tracker.place()["ambient"]).
- Per-save texts live in the save's kv table, outside the turns (db.Save.set_kv), so /undo keeps them:
  "note" (Author's Note: in the user message as style, its words NOT known to the audit), "essentials"
  (Plot Essentials: a section before CARDS, known like lore), "notes" (the player's notebook: never in any
  prompt). main.text_setting / notes_command / export_story implement the commands. Loot, EP growth (award_xp), the world moving
  on (absence_events + new_scene), and the debug record all live here. Advisor skills (world.json
  `advisor_skills`): their words are written by the engine (advisor_speech), never by the narrator.
  advisors.analyze answers by topic (topic_of reads the player's own words: evolve, where, guide, self,
  analyze; or the subject of "who is X"). suggestions() is the engine's "what next" list (quest step,
  evolution, a namer, people, exits; each with "Type: ..."): the advisor says the important ones unasked
  ("suggests", once per scene), /hint shows them to anyone. With an advisor, a plain question (ASKING) is insight.
  A nameless player (chargen: empty name) has p["nameless"] and the name "Nameless <race>". be_named:
  social.give_name (model suggests, engine validates, else naming.names), then naming.evolve_on_naming
  evolves through a requires_named step at once, after naming.evolve_sleep_minutes of sleep.
  NPC thoughts: the engine picks the thinker (Result.thinker); npc_thought words it in a small separate
  call and audits it. Companions (state["party"], world.json `party`) are re-added to every new scene.
  Equipment: item stats come only from world.json (world.item_stats: attack, defense, heal, slot, weight,
  rarity); world.SLOTS has eight slots (weapon adds to attack, the rest to AC); engine.fighter() applies them.
  Skills: dice.SKILLS (18, D&D), dice.skill_for(raw text) picks one for a check, dice.check(..., skill=)
  adds proficiency only if dice.trained(); p["proficient"] missing = an old save = trained in everything.
  Character creation: quick build, standard array or point-buy, ability_bonus (+2/+1), pick_skills (class
  skills from world.json `classes` + 2), looks. The "auto" answer (old test answer files) skips the new steps.
  Class bonuses: world.json `starting_kits` (chargen.starting_kit, keyed by class or age): items, coins,
  skills (a list = one at random), power, growth. Every skill a kit can give needs a skill card (tested).
  Evolutions: world.json `evolutions` (keyed by race, several steps and paths) and `awakenings` (any race,
  set the class): conditions and effects are all data (open_evolutions, qualifies, evolve). Naming:
  world.json `naming`; name_npc / be_named and the costs are engine rules. Souls and feats come from kills
  (reap). Subordinates (state["subordinates"]) wait where they were named, or follow in the party.
  Openings (world.json `opening`): fixed world text is shown by the engine (Result.lead); the greeter is
  picked by the engine (first character the start place's card names), never by the narrator.
  Start quests (world.json `start_quests`, keyed by starting place): social.start_quest makes the quest and
  seeds its giver and targets in begin() before the opening scene is built (a ready-made scene gets them
  too); kill targets have power_ratio of the player's power; rewards (reward_coins, reward_items, a shop
  item keeps its effect) are paid in finish_quests. With a start quest there is no general greeter. Tests
  and playtests start without one unless they ask (make_save(start_quest=True), scenario "start_quest").
- cards.py: only keyword-matched cards reach the narrator, within config.CARD_CHAR_BUDGET; matches with
  no room left go in as their opening sentence. Card count does not cost context, generic keys do.
- tracker.py: inventory, quests, journal, places, story digest, name matching.
- scene.py: generated once on arrival and saved. Hidden items never appear in narrator prompts.
  scene.ambient(): background life ("townsfolk going about their day") from world.json `ambient` (`life`
  rules matched on the place's name, features and shop; `empty` words matched on the NAME only; `max`).
  Decided once by the engine, saved as scene["ambient"], shown to the narrator as scenery. Acting on it is
  refused in resolve() with its own message. A scene or a world without it behaves as before.
- audit.py: sentence-level rules (names, objects, sudden events, unrolled arrivals, time skips, absent canon
  characters acting, the game's notes copied into the story: LEAKS) plus two "rewrite, never delete" checks:
  third person (index -2) and a sentence copied from an earlier narration (REPEAT). Invented people and
  places: ungrounded() flags a PEOPLE_WORDS / PLACE_WORDS word when nothing of its GROUPS is in `grounds`,
  the words of what is really here (built in build_prompt from the scene, the engine result, the player's
  text and the cards of this place, the people present and the player's skills; NOT keyword-matched lore).
  REFERENTS ("the figure", "the beast") are added when anyone is present. Tune the lists only against
  tests/labeled_narration.json (408 real sentences labeled by hand; the test holds the catch and
  wrong-flag rates) and check new real narrations afterwards: the lists were tuned on that file.
- narration.build_prompt returns (system, user, facts, known, vocab, absent, grounds, earlier). If the prompt
  is too long for the context it drops the digest, then the last cards, then the style reference
  (narration.LEFT_OUT, shown by /debug); the rules are never cut.
- config.py: update() and save_settings() change the model settings live (settings panel, /settings).
- llm.py: every call streams; JSON reading stops at the first complete object (then reads one more chunk:
  Ollama's closing chunk carries prompt_eval_count); token and time caps; progress and perf reported
  through ui.progress / ui.perf. Every call is recorded (label, seconds, prompt chars and real prompt
  tokens, output tokens, speed); take_calls() hands them over. config.SEED fixes the model seed (playtests).
  config.DIRECTOR_ON_CPU (SGM_DIRECTOR_GPU=off) sends num_gpu 0 for a director that differs from the narrator.
- debuglog.py: one record per turn, with that turn's model calls. prompt_size / cut_off detect a prompt
  Ollama silently cut (it keeps half a context: many more characters per token than real text has).
- playtest.py (`sgm playtest`): scenarios in playtests/NN-name.json (character, start scene, inputs, engine
  checks; "mock" is how the offline test reads each input), gold set in playtests/gold_actions.json. It
  plays in a temp save folder, offline, with seeded dice: engine.take_turn(save, text, rng) and
  engine.begin(save, rng, scene) take the dice and a ready-made start scene for that. Reports go to
  playtests/reports (commit the .md, never the .jsonl). tests/test_sgm_playtest.py plays every scenario
  offline; a new scenario must pass its own checks there.
- main.py: the game loop and every slash command. The app (tui.py) runs main.main() unchanged in a thread,
  so a command exists once: add it to main.COMMANDS (/help and the app's autocomplete read it) and to the
  dispatch in main.play(). tui.ARG_COMMANDS lists the ones autocomplete leaves open for an argument.
- cli.py: the tools (`sgm import-aid | worlds | refresh | wiki | migrate | playtest`), routed by
  __main__.TOOLS. importer.py turns an AI Dungeon story card export into cards.json (the gitignored
  `Anime World_*.json` at the root is the Tensura export). wiki.py works with any MediaWiki site: pages go
  to worlds/<id>/wiki_cache, suggested card fixes to proposals.json for the owner to approve.
- ui.py: plain-terminal output, with a backend hook the app replaces.
- tui.py: the Textual app. The game runs unchanged in a thread; stdout/stdin are redirected. Display
  goes through one ordered queue (typewriter, dice animation). Autocomplete reads the scene from the
  status-bar call. No hex colors here: every color is a role (ACCENT, DIM, GREEN...) that set_palette()
  rebinds, CSS uses them as $sgm-accent etc., and widgets built with themed(make) are redrawn when the
  theme changes. Textual's theme must be ansi-dark / ansi-light so the terminal's own background shows.
  Do/Say mode (ctrl+t, self.mode): Say wraps text typed at the story prompt with engine.speech().
- art.py: original ASCII art (PLACES and RACES chosen by words, EVENTS for big moments). Generic, never
  world-specific. tui.EVENTS gives each big moment a picture key; banner_text draws it (twinkle frames for
  evolution and naming); show_engine shows the place picture once per new location (self._art_place);
  SHAKE lines jolt the log. main.sheet_lines / inventory_lines are framed (the app trims leading spaces).
- theme.py: the color roles. Reads the active Omarchy theme's colors.toml (config.THEME_FILE), builds the
  roles with a readability check, falls back to CLASSIC. The app polls the file every 2 seconds.
- The version lives only in pyproject.toml; config.VERSION reads it.
- db.py: one SQLite file per slot, a full state snapshot per turn (undo/retry).
- worlds/<id>/world.json (rules) and cards.json (story cards) are user data. Features must be driven by
  world.json settings, never hardcoded to Tensura.

## Rules for working in this repo
- The build plan is FABLE_PROMPT.md (phases and working rules). The owner's choices are in DECISIONS.md.
  Read both before starting a phase; TASKS.md says which phase is next.
- One phase at a time (FABLE_PROMPT.md section 8): a plan of 8 lines or fewer first; ask the owner before
  building anything about lore, game feel, taste or downloads; update CHANGELOG.md (new version heading),
  CLAUDE.md, README.md and TASKS.md; commit, never two phases in one commit; report, then stop and wait for
  "continue". A bug outside the phase goes in the report and TASKS.md, fixed only if small and blocking.
- Never accept wiki proposals or change lore on the owner's behalf.
- Never overwrite worlds/*/cards.json, wiki_cache/, proposals.json or saves (~/.local/share/sgm/saves)
  without a backup.
- Every behavior change needs a test. Never let model output change game state without validation.
- Ask before deleting files, rewriting git history, running destructive commands or anything with sudo,
  and before pulling or deleting Ollama models (say how many GB).
- Do not use em dashes in anything written for the user.
