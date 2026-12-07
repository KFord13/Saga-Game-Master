# SGM: Saga GameMaster (v0.14)

A local text adventure for anime worlds. Python owns the truth (dice, inventory, quests, the scene,
the world clock). The model only reads your input and describes what the engine already decided.

## Install (once)
    uv sync
    bash scripts/install.sh        # the `sgm` command, the app-launcher entry, ~/.config/sgm/env
    bash scripts/ollama-tune.sh    # optional but recommended: lets the 12k context fit your GPU
    sgm migrate "/path/to/your/old/sgm-v03"   # bring over your card fixes and wiki downloads

If you move or rename this folder, run `bash scripts/install.sh` again: the `sgm` command remembers
the folder's path. Your settings in ~/.config/sgm/env are only loaded by the `sgm` command, not by
`uv run python -m sgm`.

## Play
    sgm                 the app            sgm --plain        the plain terminal version
    sgm worlds | wiki ... | import-aid ... | refresh N | migrate OLD_DIR    tools

In the app: numbered choices are menus (arrow keys, Enter), type `/` for commands, Tab completes, up/down choose (or recall earlier inputs),
Esc closes suggestions / shows the story instantly / jumps back to the latest, PgUp/PgDn scroll,
F2 (or /settings) changes the model, context and temperature while you play, ctrl+q quits. Hold Shift while dragging to select text (or set SGM_MOUSE=off).

Like AI Dungeon: ctrl+t switches between Do (what you do) and Say (what you say, word for word; the story
shows it exactly as you typed it). /note sets an Author's Note (tone, pacing, focus), /essentials sets Plot
Essentials (background the narrator always knows), /notes is your own notebook (the model never sees it),
/export writes the whole story to a markdown file. In the plain terminal, /say TEXT and /do TEXT.

Your character works like Baldur's Gate 3: six abilities (quick build or point-buy, then +2/+1), 18 skills
you may be trained in (the game picks the skill from your words), eight equipment slots, item rarity and
weight. /stats is the full character sheet, /inventory shows every slot and the backpack.

The app draws ASCII art: a picture of each new place, your race's portrait on the character sheet, and art
for the big moments (evolution, a name, a level, a quest, victory, a critical hit, a fall).

Every starting place opens with its own small job, so you always know where to begin. Stuck? /hint lists what you could do next, with the exact words to type (no time passes). With an advisor
skill like Raphael, ask it anything ("Raphael, where am I?", "what should I do?", "how do I evolve?", "who is
Benimaru?"); it also speaks up by itself with the next step of a quest, an evolution you can take, or someone who
could name you.

Start without a name (press Enter at the name question). In Tensura a name given by someone far stronger is power:
win their trust (talk, help them, finish their job), then ask them to name you. They choose the name, you are bound
to them, you grow stronger, and if your race has a step that needs a name you evolve in a deep sleep.

The app's colors follow your active Omarchy theme and change with it while the game runs (the welcome
box says which theme it is following). Without Omarchy it uses its own colors; SGM_THEME=classic keeps
those on purpose.

## How the game stays honest
- Your text is read as one action. Fragments ("sword") are refused and cost nothing.
- You can only take what is visible, use what you carry, talk to or attack who is present, and
  travel through real exits or known places. Refusals never reach the narrator.
- Scenes are generated once on arrival and saved. Hidden items stay hidden until a search roll.
- New arrivals come from dice (encounters) and quests. Loot and coins come from a dice table.
- Shops, prices, evolutions, companions and how people feel about you are engine rules from world.json.
- Fights are dice against armor, and every roll shows your chance first. You can attack, `defend`
  (harder to hit for a moment), drink a potion, `equip` better gear, or run (an Agility roll; fail and
  you take a hit). Stronger foes are much stronger: each power tier is +5 to hit and x3 damage.
- Travel takes real time on the world map (world.json `geography`): a few hours inside a region, days to a
  neighboring country, weeks across the continent, on foot. A part of a town (a guild hall, a market) is as
  far from other places as its town. Places off the map still take 4 hours.
- While you are away, the world rolls its own events (attacks, fires, festivals). Coming back,
  you see the damage, the mood, and who left.
- Attacks have causes: threats (monster nests, bandits, armies; world.json `threats`) strike places they can
  reach, and the dice weigh the threat's power against the place's defense (its own, or its ruling faction's,
  world.json `factions`), +5 a tier like any fight. A strong city drives raiders off; a weak town can be
  overrun, with its dead counted and survivors in the streets instead of vendors.
- The world's dice belong to the save, not to your turn: /retry never changes what happened while you were
  away, and every event is written in the save's dated chronicle.
- Busy places (a city, a market, a guild, a village) have background life the engine wrote down, such as
  "townsfolk going about their day" (world.json `ambient`). It is scenery: these people never talk to you or
  act, and the game says so if you try. Empty places (a cave, a dungeon floor) have none.
- Every narration is checked sentence by sentence; bad sentences are rewritten or deleted: invented names,
  objects, people and places the scene does not have, sudden events and arrivals, time skips, and the game's
  own notes copied into the story. A sentence copied from an earlier narration is sent back for new words.
- The narrator gets the scene, your inventory, your quests, the last 20 facts in full and a
  day-by-day digest of everything older, all written by the engine, never by the narrator.

## Settings (~/.config/sgm/env)
SGM_MODEL, SGM_DIRECTOR_MODEL, SGM_DIRECTOR_GPU=off (a different director model on the CPU only; measured slow), SGM_NUM_CTX (12288), SGM_TEMP (0.8), SGM_AUDIT (rules|strict|names|off), SGM_DEBUG=1 (per-turn log),
SGM_TYPEWRITER=off, SGM_TYPE_SPEED (450), SGM_MOUSE=off, SGM_THEME=classic (SGM's own colors, not the Omarchy theme's).

## Tests
    uv run python -m unittest discover -s tests -b       # offline: no Ollama, no internet
    sgm playtest --quick                                 # 2 minutes against the real model
    sgm playtest                                         # all scenarios and the gold set (about 20 minutes)
    sgm playtest 5 6 --model M [--director D]            # some scenarios with another model

A playtest plays scripted scenarios (playtests/*.json) against your model and writes a report to
playtests/reports/: how long each step took, how big the prompts really were, what the audit caught,
which inputs were read wrong, and some narrations to read. It never touches your saves.

See CHANGELOG.md for what changed, CLAUDE.md for the architecture, TASKS.md for what comes next.
