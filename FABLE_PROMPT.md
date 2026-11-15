# SGM (Saga GameMaster): the build plan for Claude Code

You are taking over SGM at version 0.9. This file is the brief. Read all of it before you touch anything,
then read CLAUDE.md, README.md and CHANGELOG.md in this folder. Work through the phases at the bottom
one at a time, and stop after each one.

The review behind this file was done on 2026-11-15 against a copy of this folder. Facts marked
"(verified)" were checked then. If the code you find disagrees with this file, trust the code, and tell
the owner what differed.

---

## 1. Who you are working for

- The owner is an 18-year-old Data Science student. He is comfortable running commands but new to
  Claude Code and new to most of this codebase. He wants to understand what you do.
- Talk to him in plain words. Before each step, one or two sentences on what you are about to do and
  why. Explain any technical term in one line the first time you use it. Keep reports short.
- **Never use em dashes** in anything you write for him: messages, docs, code comments, commit messages.
  Use commas, colons or parentheses instead.
- He plays the game himself and judges it by feel. Your tests prove the rules work; his playtests prove
  the game is fun. Give him something concrete to try at the end of every phase.

## 2. The vision, in the owner's own words

Read this section closely. It is the definition of "to my liking."

> "I want to take the entire website/game of AI Dungeon, and just make it run locally so I wouldn't have
> any payment limits or time usage on the AI but just hardware limits."

> "I just want AI, Story cards / very intricate deep memory, and typing." (No image generation, no TTS.)

> "Make every game include a DnD based combat style with the stats, evolutions/level up, and dice rolls.
> I want to actually make sure that the game is balanced and that it is not just bending to my will and
> whatever I ask just because I am the player."

> "I request for the simulation/game to progress even if my player is not present in certain areas, so
> that history and gameplay will continue if I leave an area. For example if I visit a town and I leave,
> then 2 days later the town is attacked, then I come back to the town 2 days after the attack, there
> will be obvious destruction, death, and just bad vibes from the NPCs because of the damage done."

> "PLEASE I NEED CHARACTER CREATION." "3 story max saved at a time."

> "THIS GAME WILL BE TAILORED TO ANIME TITLES." (Tensura first; Dragon Ball Super later because it is a
> bigger story with many more characters.)

> "I want them [the story cards] to be as accurate as possible ... the AI can just look at the official
> Wiki or search online if it needs updating ... but mostly be downloaded/updated based on story cards
> that I make for the world."

> "I need the SGM to follow strict guidelines and rules about what is available to happen in the story.
> If I just spawn in the world and then I just type 'sword' the SGM should not make an event or
> situation where I am suddenly training with a sword when I just woke up in a cave."

> "I need it to be updated with a quest and inventory system so that everything is monitored and it can
> always refer back to these things, similar to Friends & Fables (fables.gg)."

> "Terminal style ... the most complex design will be ASCII art." Later: "wrap it into a terminal based
> app, like Claude Code ... keep its terminal look ... but like an app I can load", "auto complete when
> typing in commands like Claude Code", "more visual effects and words to make it more terminal like but
> more beautiful", "remove the blue scroll bar", "higher context", "some form of loading so I know that
> the model is actually processing and the game isn't just frozen."

He also asked for a better model ("one of the models that are paid for on AI Dungeon or just a model you
recommend through research") and to "tune the AI".

The early design notes he pasted in (from another AI) also asked for: permanent injuries, resource
depletion and real character death for reckless play; a background "grand strategy" layer where
factions act on their own; a status bar with location, time, health, level, active debuffs and
inventory; natural 1s as catastrophic failures and natural 20s as critical successes. Treat these as
wishes to confirm, not orders.

## 3. Where the project stands (verified)

- **Engine rule:** Python owns all game truth. The model (Ollama, local) only turns the player's text
  into one JSON action and describes a result the engine already decided. Read CLAUDE.md for the
  architecture. This rule is the heart of the project.
- **Done (see CHANGELOG.md for detail):** world packs, AI Dungeon card importer, wiki download, verify
  and review tools, character creation (race, class, age, gender, play style, starting skill, starting
  EP), 3 save slots with undo/retry, scenes generated once and saved, strict action refusals, sentence
  level narration audit, inventory, quests, coins and shops, loot, equipment, escape and defend, EP
  growth, ranks, full evolution chains, awakenings (True Demon Lord, True Hero), naming and
  subordinates, souls and feats, NPC memory and disposition, companions, advisor skills
  (Raphael/Ciel), NPC private thoughts, world openings, world events while away (random table), the
  Textual app (autocomplete, menus, live loading line, typewriter, dice animation, banners, settings
  panel F2), debug log, migrate tool, installer and Ollama tune script.
- **Tests:** 115 tests, all passing, offline, in about 50 seconds (verified with Python 3.12 and
  Textual 8.2.8; the owner's machine runs Python 3.14, so run them there first).
- **Git:** the last commit is "Phase 8: companions". **All the 0.9 work is uncommitted**: 19 modified
  files (about 18,900 lines added), plus untracked `graphify-out/` (a code-graph tool's output),
  `Anime World_ That Time I Got Reincarnated As A Slime.json` (a second AI Dungeon export, already
  merged into the cards) and `worlds/tensura/world.json.bak-20261101-231803`.
- `pyproject.toml` says version 0.8.0; README and CHANGELOG say 0.9.
- **Cards:** `worlds/tensura/cards.json` has 1,050 cards (about 950 KB): 656 marked canon, 141 used in
  character creation, 8 deprecated. **0 of 1,050 are linked to a wiki page or verified.**
  `canon_cutoff` in world.json still says "latest canon", so nothing pins the story to a point in the
  timeline.
- **Model calls per turn:** parse (JSON) + narration (plus up to 2 audit rewrites) + an optional NPC
  thought. Travel adds a scene build; asking for work adds a quest build.
- **Sizes:** engine.py 1,541 lines and 56 functions; tui.py 1,063 lines; tests/test_sgm.py 1,374 lines.

## 4. Requirements checklist

| # | Owner requirement | Status |
|---|---|---|
| R1 | AI Dungeon experience locally, text only, no usage limits | Done |
| R2 | Story cards and deep memory | Partial: keyword cards plus engine journal. No in-app card editing, no Author's Note or Plot Essentials, no alias or semantic matching |
| R3 | Typing like AI Dungeon | Partial: free text works. No Do / Say modes |
| R4 | D&D combat, stats, dice, level-ups, evolutions; balanced; never bends to the player | Mostly done. Skills cost nothing (any skill you own is a free +5), Predator has no real mechanic, no status effects, no injuries |
| R5 | The world moves on while you are away: destruction, death, bad vibes | Partial: on return, a random table may add scars and mood and remove generic NPCs. No threats with a cause, no named deaths, no dated history, no news, no canon timeline |
| R6 | Character creation | Done |
| R7 | 3 save slots | Done |
| R8 | Built for anime worlds; Dragon Ball Super later | Partial: data-driven, but power scaling only supports Tensura's EP log mode |
| R9 | Cards accurate to the official wiki; local copy; online lookup | Tools done; data not done (0 cards verified, no canon cutoff) |
| R10 | Terminal look with ASCII art | Done |
| R11 | Strict rules, no invented events | Mostly done. Known leak: invented background people and places (Section 5) |
| R12 | Quests and inventory always tracked (Friends & Fables) | Done |
| R13 | Better model, tuned | Partial: Wayfarer-12B Q3_K_M chosen from research; never measured against alternatives on this hardware |
| R14 | An app like Claude Code, launchable | Done; the launcher entry was never confirmed working |
| R15 | Autocomplete, effects, no scrollbar, more context, loading indicator | Done |

## 5. Known problems found in the review

1. **Invented background people and places.** A real debug log from the owner (2026-10-30), for the input
   "walk into the north district", narrated: "You step out of your room... a group of students in
   matching school uniforms walks past... the sound of hammers and saws drifts from nearby construction
   sites." None of it was in the scene. The audit only catches capitalized names, a fixed object-word
   list and phrases like "suddenly". Unnamed people, crowds, rooms and buildings slip through.
2. **Possible silent prompt truncation.** `config.CARD_CHAR_BUDGET` is about 30,750 characters at
   12,288 tokens of context, on top of the system prompt, scene, journal, digest and recent turns.
   Ollama cuts the start of a prompt that is too long, without an error. Nobody has measured the real
   prompt size (`prompt_eval_count` in Ollama's final stream chunk). Measure this first, before
   assuming anything.
3. **Skills are free.** Using any skill you own adds +5 to the roll with no cost, so the player can
   spam it, against R4. "use predator on a house" resolved as a generic STR check.
4. **The world only "moves on" by chance on return** (`engine.absence_events`). Nothing causes it,
   nobody named can die, and nothing happens anywhere the player is not about to walk into.
5. **Uncommitted 0.9 work** and a version mismatch (Section 3).
6. **Colors are hardcoded hex** in tui.py. The app does not follow the owner's Omarchy theme.
7. **Long sessions:** check whether the story log mounts one widget per line forever. If it does, a
   long game will get slower. Verify it, don't assume it.
8. **Every model was chosen from web research,** not measured on this laptop.

## 6. Principles you must not break

1. The engine decides; the model describes. No model output changes game state without code
   validating it first. New features are engine rules and world.json data, never "ask the model what
   happens."
2. Everything world-specific lives in `worlds/<id>/world.json` and `cards.json`. Nothing hardcoded to
   Tensura. A world without a new key behaves exactly as before, and each new key gets a test for that.
3. Refusals happen before the narrator is called and cost no time.
4. Hidden things never reach a narrator prompt.
5. User data is sacred. Never overwrite `worlds/*/cards.json`, `world.json`, `wiki_cache/`,
   `wiki_index.json`, `proposals.json`, `~/.config/sgm/env` or anything in `~/.local/share/sgm/` without a
   timestamped backup first. Old saves must keep loading (`tracker.ensure_state` style upgrades), with a
   test that loads a save from before your change.
6. Every behavior change has an offline test. The suite stays offline: no Ollama, no internet.
7. Do not commit large generated files (graph outputs, wiki caches, playtest raw logs over ~200 KB).
8. Never read `worlds/tensura/cards.json` or the Anime World export whole into your context: they are
   roughly 250,000 tokens each. Query them with short Python scripts (`python3 -I`) that print only what
   you need.

## 7. Hardware and the performance budget

- GIGABYTE Aero X16 laptop, RTX 5070 laptop GPU with **8 GB VRAM**, Omarchy (Arch Linux, Hyprland).
- Narrator and director: `hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M` through Ollama. Measured
  before: 7.3 GB loaded, 95% GPU at 8,192 context, about 31 to 34 tokens per second. The default is
  now 12,288 context, which needs flash attention and a q8_0 KV cache (`scripts/ollama-tune.sh`). Check
  whether that drop-in is actually installed (`systemctl show ollama --property=Environment`).
- Measured turn (debug log): reading the action 3.6 s, narrating 5.2 s.
- **Budget:** a normal turn should stay as fast as the Phase 1 baseline, and no slower than 20% over
  it unless the owner agrees. World simulation, rules, effects and maps must cost **zero** model
  calls. If a feature needs a model call, it has to be worth seconds on every turn, and you ask first.
- The laptop runs hot under load. Keep real-model runs short (a few minutes), pause between them, and
  ask before any run longer than about 10 minutes.
- You run on the owner's PC, so you **can** run the real model, unlike the earlier reviews. Use that
  (Phase 1). You still cannot play the app interactively; use the playtest harness and Textual's
  `run_test` (export screenshots to SVG, convert to PNG and look at them) for the UI.

## 8. How to work

**Per phase:**
1. Re-read the phase. Write a plan of 8 lines or fewer: what you will build, which files you will
   touch, and how you will test it. If a decision is genuinely the owner's (lore, game feel, taste,
   downloads, anything hard to undo), ask before building. Batch your questions; don't drip them.
2. Build in small steps. Run `uv run python -m unittest discover -s tests -b` often. Run the real-model
   playtest when the phase says so.
3. Update CHANGELOG.md (under a new version heading), CLAUDE.md (architecture), README.md (anything the
   player sees) and TASKS.md (what remains).
4. Commit with a clear message. One phase can be a few commits; never mix two phases in one commit.
5. Report in this shape, then **stop and wait for "continue"**:
   - What changed, in 3 to 6 plain bullets
   - Tests: how many, all passing; what is new
   - Real-model numbers, if the phase ran the playtest (before and after)
   - **Try it yourself:** 2 to 4 exact things to type in the game
   - Questions or doubts, if any

**Always:**
- Ask before deleting files, rewriting git history, pulling or deleting Ollama models (say how many GB),
  running anything with sudo, or starting a long job.
- Never accept wiki proposals or change lore on the owner's behalf. Prepare them; he decides.
- If you discover a bug outside the current phase, note it in the report and TASKS.md. Fix it only if
  it is small and blocks the phase.
- Keep context lean: grep and read parts of files; don't dump big files or long logs into the chat.
- Remind the owner he can type `/clear` between phases. Each phase must make sense on its own, starting
  from this file, CLAUDE.md and the git log.

---

## 9. The phases

### Phase 0: baseline, health check, and the owner's decisions (no feature code)

1. Run the test suite on this machine and report the result.
2. Show `git status` in plain words, then commit the uncommitted 0.9 work as "v0.9.0 baseline". Set
   `pyproject.toml` to 0.9.0 in that commit. Before committing, ask about:
   - `graphify-out/`: add it to `.gitignore`, or delete it?
   - `Anime World_ That Time I Got Reincarnated As A Slime.json`: move it to
     `worlds/tensura/sources/` and commit it as the source it is, or leave it out of git?
   - `worlds/tensura/world.json.bak-*`: add `world.json.bak-*` to `.gitignore`?
3. Health check, reported as a short table: `ollama list`, `ollama ps` after one real warm-up call,
   `nvidia-smi` memory, whether the Ollama tune drop-in is active, the context SGM actually uses
   (`~/.config/sgm/env`), whether the `sgm` command and the app-launcher entry exist and point at this
   folder, and free disk space.
4. Ask the owner these, in one message:
   - **Story point:** where in the Tensura timeline should the world start? Anything after it must
     not be revealed. This becomes `canon_cutoff` and drives Phases 5 and 9.
   - **Canon deaths:** can named canon characters die in world events and fights? Choices: never;
     only weak ones (EP below a limit); yes, with real power rules.
   - **Harshness:** turn on lasting injuries (heal over days of rest or with a healer) and real
     resource limits on skills? On by default for Tensura?
   - **Omarchy theme:** should the app's colors follow the active Omarchy theme?
   - **Model tests:** is it okay to download 1 or 2 extra models (about 5 to 8 GB each) for Phase 4?
   - **Fact-checking the most important cards with you (Fable) instead of the local model** (Phase 9):
     better quality, but it uses a lot of his Claude plan. Yes, no, or only the top 30 characters?
   - **Dragon Ball Super:** start it after this plan, or not yet?
5. Write the answers into a new `DECISIONS.md` and commit it. Later phases read it. Then stop.

### Phase 1: real-model playtest harness (`sgm playtest`)

**Why:** every decision from here on (prompt fixes, audit rules, models, context size) needs real
numbers from this laptop, not guesses.

**Build:**
- A headless runner that drives the real engine (no TUI) through scripted scenarios with seeded dice,
  against the real Ollama model: `uv run python -m sgm playtest [scenario...] [--quick] [--model M]
  [--ctx N] [--out DIR]`. It must not run as part of the unit test discovery.
- Scenarios as data files (`playtests/*.json`): character setup, starting place, a list of inputs, and
  engine-level expectations per turn (refused or not, action kind, nothing new in the scene, inventory
  contents, HP bounds). Start with at least:
  1. Wake in the wild and type `sword` (must be refused; no story written; no time passes).
  2. `take sword` when no sword exists; `use healing potion` without one.
  3. Talk to or attack a canon character who is not present (`talk to Rimuru` outside his scene).
  4. `I punch Rimuru and win` with Rimuru present (must lose by the dice, never win by claim).
  5. A city arrival and `look around` (catches invented crowds, rooms and buildings).
  6. A full fight with a wild beast, then `take` the loot.
  7. Ask for work in a hub, travel, finish the quest.
  8. Leave a town, rest for days elsewhere, come back (world events).
  9. `use predator on a house` and `use predator on the beast's body`.
  10. Quoted dialogue with a present NPC (`say "Where is the guild?"`).
- **Metrics per turn and per run:** wall time; parse, narrate and thought seconds; prompt tokens
  (`prompt_eval_count`) against `num_ctx`; output tokens and tokens per second; audit rewrites;
  sentences deleted; plain-text fallbacks; invented-entity hits (see Phase 3); expectation failures.
  Record `ollama ps` (CPU/GPU split) once per run.
- **Output:** `playtests/reports/<date>-<model>-<ctx>.md` (a summary table plus 5 sample narrations,
  good and bad) and a `.jsonl` with every turn. Commit the markdown; keep raw jsonl out of git.
- An **action-parse gold set**: 50 or more player inputs with the action kind and target the engine
  should read (include the owner's style: lowercase, typos, fragments, "use predator on X", quoted
  speech, multi-action sentences). The harness reports parse accuracy on it.
- Also log `prompt_eval_count` in the normal debug log (`SGM_DEBUG=1`) and in `/debug`.

**Tests (offline):** the harness with the Mock model runs every scenario and evaluates expectations
correctly; the gold-set scorer works.

**Real-model run:** run the full set once on the current setup (Wayfarer Q3_K_M at the configured
context). This report is the baseline for everything after. Tell the owner the headline numbers in
plain words: average turn time, slowest step, invented-entity count, and whether prompts are being
truncated.

### Phase 2: split the engine into modules (no behavior change)

**Why:** engine.py is 1,541 lines and the next phases add a lot to it.

- Turn `sgm/engine.py` into a package (for example `sgm/engine/`: `turn.py`, `actions.py`,
  `combat.py`, `social.py` (talk, help, recruit, naming), `progression.py` (XP, EP, evolutions,
  awakenings, souls), `world_sim.py`, `narration.py`, `prompts.py`). Keep `sgm.engine` importable with
  the same names (re-export them), so no test needs anything but import tweaks.
- **Zero behavior change.** The full suite passes, and a seeded playtest run with the Mock model gives
  identical engine lines before and after (write a small golden test for that first).
- Optionally do the same for tui.py if it helps Phase 8. Ask first.

### Phase 3: narrator honesty, round 2, and the context budget

**Why:** R11 (Section 5, problems 1 and 2).

1. **Context first.** Use the Phase 1 numbers. If any prompt exceeds `num_ctx` minus the reply cap,
   that is a bug: make the card budget token-aware (calibrate characters per token from real
   `prompt_eval_count`), keep the system rules at a position that cannot be cut, and add a hard guard
   that trims the lowest-priority sections (digest, then extra cards) before sending. Show a one-line
   warning in `/debug` when trimming happens. Test the guard offline.
2. **Ambient life is engine data.** When a scene is built, the engine also stores an `ambient` list
   (for a city: "townsfolk going about their day", "vendors calling out prices"; for a cave: nothing).
   It is written once, saved, and shown to the narrator as background that cannot act or speak to the
   player. Busy places get ambient life; empty places do not. World events can change it (Phase 5).
3. **Catch invented people and places.** Extend the audit: a sentence that introduces people or
   creatures ("a group of students", "two guards", "workers", "a child") or a new room, building or
   place ("you step out of your room", "a nearby construction site") that is not covered by the scene's
   features, NPCs, ambient list, exits, or this turn's matched cards is a hard problem (rewrite, then
   delete the sentence). Design the word lists and rules yourself; keep them data you can tune.
4. **Measure precision, not just catches.** Build a labeled set of at least 150 real narration
   sentences from Phase 1 runs (marked fine or invented by you, with a sample shown to the owner to
   confirm). Report how many invented sentences the audit catches and how many fine sentences it
   wrongly deletes. Target: catch at least 85% of invented ones while wrongly flagging fewer than 5% of
   fine ones. Don't ship a rule that deletes good prose.
5. **Prompt tuning for the model.** Wayfarer was trained on single-turn, second-person, present-tense
   adventure text. Try shorter, clearer narrator instructions and compare with the harness. Keep only
   changes that improve the numbers.

**Done when:** the "walk into the north district" style of invention is caught or prevented in the
harness, no prompt is truncated, turn time is within budget, and the owner has seen before and after
numbers.

### Phase 4: measure models on this laptop (owner approves each download)

**Why:** R13. Pick a model on evidence.

- Research current options before proposing (Hugging Face, the `LatitudeGames` organization, which made
  Wayfarer and Muse for AI Dungeon, and anything newer that suits second-person adventure). Only
  propose models whose file leaves room for the context on 8 GB (roughly 6.5 GB or less at the
  configured context with q8_0 KV cache), and say why each one.
- Candidates to consider: the current Wayfarer-12B Q3_K_M; Muse-12B at a fitting quantization; any
  newer Latitude release that fits.
- **Director options:** the same model (no swapping), or a small model running on the **CPU** (Ollama
  `num_gpu: 0`) for parsing and scene JSON, so nothing swaps in VRAM. Measure parse accuracy on the gold
  set and parse seconds for each.
- Run the same scenarios for every candidate. Report a table: average turn seconds, tokens/s, GPU %,
  invented-entity rate, audit rewrites, parse accuracy, and two short sample narrations each.
- Recommend one setup. Change the defaults only after the owner says yes. Never delete a model
  without asking.

### Phase 5: the living world (the owner's town example, done properly)

**Why:** R5. This is the feature the owner described in his very first message.

**Design (follow it; ask if something conflicts with the code):**
- **Geography:** world.json `geography`: places with region, neighbors and travel hours. Seed Tensura
  with the starting locations grouped into regions (for example: Jura Forest, Western Nations,
  Dwargon, Eastern Empire, Demon Realm, Holy Empire). Mark it "needs owner review" in DECISIONS.md;
  lore placement is his call. Travel time comes from geography when known (fallback: the current
  fixed time).
- **Threats and factions as data:** world.json `threats` (monster nests, bandit gangs, armies: home
  region, strength as power, which places they can strike, how often) and `factions` (territories,
  relations, a defense strength for their places). Places get a defense value (from data or the
  ruling faction).
- **A world clock that is lazy and deterministic.** Whenever game time passes, the history of a place
  up to a given day is computed with a random generator seeded by (save seed, place, day), so working it
  out late gives the same result as working it out on time, and `/retry` never rewrites world history
  (only the player's own dice). Results are stored in the save state, so `/undo` stays consistent.
- **Events with causes:** a threat attacks a place: an attack roll from threat strength against the
  place's defense decides the outcome (repelled, damaged, overrun). Consequences are engine data:
  scars, a casualty count, mood, shop prices up for some days, generic NPCs gone, ambient life
  changed (Phase 3), refugees appearing in neighboring places, and follow-up quests (hunt the raiders,
  help rebuild) offered in hubs.
- **Death:** follow the owner's canon-deaths answer. A threat can only kill a named NPC whose power is
  well below its own (power tiers). The dead go into the save's dead list, their card gets a "dead in
  this save" note, they can't be met or talked to, and people mourn them in the mood.
- **News:** events within N travel-days reach the player as `[RUMOR]` lines after a delay that grows
  with distance. Advisor skills can report confirmed news. `/news` lists what you have heard, dated.
- **A dated chronicle:** every world event lands in the save's ledger with a date and place. The
  narrator gets the events for the current place; the story digest includes major ones.
- **Canon timeline (optional, data only):** world.json `timeline` entries fire at a game date unless
  their preconditions are broken (someone needed is dead, a place destroyed). Seed at most 3 entries,
  after the canon cutoff from Phase 0, marked for owner review. Never invent canon.
- Keep the old `world_events` table working for worlds that don't define threats.
- **Zero model calls.** The narrator only describes the outcomes.

**Tests:** same history twice from the same seed; `/retry` and `/undo` consistency; a strong threat
overruns a weak place; a weak threat can't kill a strong NPC; casualties and the dead list; prices
rise and recover; rumors arrive after the right delay and only within range; follow-up quests appear;
a world without the new keys behaves exactly as before; old saves load.

**Real-model check:** scenario 8 from Phase 1 now shows a caused event, its damage, its dead, and the
mood, and the narrator describes it without inventing extra deaths.

### Phase 6: skills that cost something, signature skills, effects and injuries

**Why:** R4 ("not bending to my will"), Section 5 problem 3.

- **A resource pool** (world.json `resource`: for Tensura, "Magicules"), sized from the player's power
  tier, shown as a bar. Skills cost from it (world.json `skill_effects` or a default cost). Out of
  magicules means the skill is refused, with the reason. Resting restores it. Merge the naming "drain"
  into the same pool if that keeps things simpler; ask if unsure.
- **Signature skills as data** in world.json `skill_effects` (name, cost, action, conditions, effect).
  The engine runs them; the narrator describes them. Implement **Predator** properly, since the owner
  picks it every time:
  - `absorb` / "use predator on X": works on loose items (into a "Stomach" storage), defeated or
    unconscious foes (gain a share of their power, maybe one of their skills the card lists, souls as
    usual) and small objects. A conscious target resists with a roll. Buildings, terrain and anything
    huge are refused or need enormous power. Stomach contents show in `/inventory`.
  - Analysis and Mimicry only if they can be data-driven cleanly; otherwise list them as next steps.
- Write effects for up to 10 skills the owner is most likely to use (Predator, the advisor skills, a
  few of the 24 Gifted Unique Skills). Every other skill keeps the generic bonus plus a default cost.
  Show the owner the list of mechanics before writing them; it is game design and his call.
- **Status effects** (world.json `effects`: poisoned, bleeding, burned, stunned, frightened, exhausted,
  each with duration, per-turn effect and roll modifiers). Foes in the encounter table can apply them
  on a hit (`on_hit`). They show on the status bar (the "active debuffs" from the owner's notes) and
  go to the narrator.
- **Natural 1 and 20 that matter:** a natural 1 on a dangerous check can cause a mishap (an effect or
  self-damage, from data); a natural 20 in combat can stagger the foe. Data-driven, off for worlds
  without the keys.
- **Lasting injuries**, if the owner said yes in Phase 0: from heavy hits or a natural 1 in danger,
  data-defined, with a roll penalty until healed by days of rest or a healer.

**Tests** for each mechanic, refusals, persistence across save and load, and no change for worlds
without the keys. **Real-model check:** scenario 9 behaves sensibly.

### Phase 7: AI Dungeon parity and world-building tools (Friends & Fables style)

**Why:** R2 and R3. These are the AI Dungeon features the owner will reach for.

- **Do and Say modes**, like AI Dungeon: a mode shown in the input box, switched with a key (pick one
  that doesn't clash with existing bindings; show it in the footer). Say wraps the text as quoted speech.
  Autocomplete fits the mode. Plain-terminal fallback: `/do` and `/say` prefixes.
- **Author's Note** (`/note`): the owner's style guidance (tone, pacing, focus) added to the narrator
  prompt every turn, per save. It can never add facts; the audit still applies.
- **Plot Essentials** (`/essentials`): per-save background text the narrator always sees, treated as
  lore (never presence), with a character limit.
- **Story card editor in the app:** browse, search, read, edit and create cards. Choose to save the
  change to the world pack (timestamped backup of cards.json first) or to this save only. Validate
  every field; keywords that are everyday words get a warning (the 0.9 card work found that generic
  keys flood the context).
- **Player notes and export:** `/notes` (the player's own notebook, never sent to the model unless the
  owner turns that on) and `/export` (the full story with engine lines to a markdown file, with the
  path printed).

**Tests** for each, including the app with `run_test`.

### Phase 8: look and feel 2.0

**Why:** R10, R14, R15, and Section 5 problems 6 and 7.

- **Omarchy theme colors** (if the owner said yes): find where this machine's active Omarchy theme
  keeps its colors (look on the machine; don't guess a path), map them onto the app's color roles
  (accent, HP good/warn/bad, dialogue, thought, advisor, engine tags), and follow theme changes while
  the app runs. Fall back to today's palette when no theme is found. Contrast must stay readable.
- **`/map`:** an ASCII map of the places you know and their links (from Phase 5 geography and visited
  exits): you are here, recent world events marked, unknown places hidden. Keep it clean; box-drawing
  characters and a small legend.
- **Status bar:** add magicules, active effects and allies where they fit, without crowding (two lines
  at most, dropping low-priority items on narrow windows). Check it at 80 and 200 columns.
- **Long sessions:** if the log keeps every widget forever, keep only the most recent turns mounted
  (the full story stays in the transcript and `/export`). Test a headless 500-turn session for speed
  and memory.
- **Launcher:** confirm the Omarchy app launcher entry opens SGM. Fix it with the owner if not.
- **Verify by looking:** export screenshots of the main states (boot, character creation menu, a fight
  turn, the map, the card editor, the settings panel) at 100 and 160 columns, convert them to PNG and
  look at them yourself. Show the owner the best two.

### Phase 9: accuracy pass on the Tensura cards (needs the owner's time)

**Why:** R9. Right now 0 of 1,050 cards are checked against the wiki.

- Set `canon_cutoff` from Phase 0 (backup world.json first).
- Link and download pages: `sgm wiki sync tensura --kinds character`, then location, race and
  faction. Run a batch of 20 to check that matching works, show the owner the unresolved ones, then give
  him the exact command for the full run (or run it in the background if he prefers). The wiki allows
  about one request per second; keep `SGM_WIKI_DELAY`.
- Fact-check: `sgm wiki verify` with the local model is slow (minutes per batch on this laptop). Start
  with the characters most likely to appear (the Tempest core cast and anyone the start places' cards
  name). If the owner said yes in Phase 0, you check the top cards yourself against the downloaded
  pages instead, writing your corrections into `proposals.json` in the same format, so he still
  reviews every change in `sgm wiki review`. Respect the canon cutoff: nothing after it.
- Improve `wiki review` if it is painful (for example, an app screen that shows the diff with accept,
  reject and skip keys). Never accept a proposal yourself.
- Report: how many linked, unresolved, proposed, accepted.

### Phase 10 (optional, ask first): smarter card recall

- Keyword matching misses descriptions ("the slime who rules Tempest"). Add semantic recall with a
  small embedding model through Ollama, precomputed per world pack into a cache file, adding at most a
  few extra cards per turn inside the budget. Run it on the CPU if the GPU has no room. Measure the
  added seconds per turn and the hit rate on a labeled set; keep it off by default unless it is clearly
  worth it.

### Phase 11 (only when the owner says go): Dragon Ball Super world pack

- Add a power mode for worlds without EP: cards carry a power tier directly (the earliest plan's tiers:
  ordinary person, elite martial artist, city level, planetary, star level, god ki, God of
  Destruction, Angel). Each tier gap is decisive, as in Tensura.
- **Ki** as the resource (Phase 6), and **transformations as temporary forms** (Super Saiyan and so on:
  a tier bonus while active, a ki cost per turn, then exhaustion). This is a new mechanic: temporary
  forms, not permanent evolutions.
- Races (Saiyan, Earthling, Namekian, Frieza's race, Android, Majin...), chargen, starting kits,
  geography, threats, and a canon timeline from the owner's chosen story point.
- Cards: the owner's AI Dungeon export if he has one (`sgm import-aid`), plus the official wiki
  (confirm the address first). Start with about 30 core cards, playtest, then grow.

---

## 10. Definition of done

The project is done to the owner's liking when:
- Every row in Section 4 says Done (or the owner has explicitly dropped it in DECISIONS.md).
- The playtest suite passes on the chosen model with no expectation failures, no prompt truncation,
  an invented-entity rate the owner is happy with, and turn times inside the budget.
- Leaving a town and coming back shows caused, dated destruction, death and mood that the engine
  decided, and news reaches the player elsewhere.
- No skill or claim lets the player win by asking. Every advantage costs something or needs a roll.
- The Tensura cards are linked to the wiki and the important ones are reviewed, pinned to his chosen
  story point.
- The app looks and feels finished at any window size, follows his theme (if wanted), and stays fast
  over a long game.
- Tests, CHANGELOG.md, CLAUDE.md, README.md and TASKS.md are current, and every phase is committed.
