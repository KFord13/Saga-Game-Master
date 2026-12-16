# SGM: Saga GameMaster

**A local, engine-driven text adventure powered by a language model narrator.**

Saga GameMaster (SGM) is a Python-based role-playing game engine that combines the flexibility of an AI-generated story with the consistency of traditional game systems. It is designed for long-running adventures in detailed fictional worlds, beginning with **That Time I Got Reincarnated as a Slime (Tensura)**.

The central design principle is simple: **the Python engine owns the game's state; the language model does not.** The model helps interpret what the player wants to do and turns confirmed results into prose. Dice, character statistics, items, quests, combat, travel, world events, and save data are handled by the game engine.

The result is a text-first, locally run RPG in which the story can be flexible without allowing the narrator to freely invent game outcomes.

> **Current version:** `0.15.0`  
> **Runtime:** Python 3.11+  
> **Local model backend:** Ollama  
> **Primary interface:** Full-screen terminal application, with a plain-terminal mode available

---

## Contents

- [Project overview](#project-overview)
- [Core design](#core-design)
- [Features](#features)
- [How a turn works](#how-a-turn-works)
- [Getting started](#getting-started)
- [Starting and playing](#starting-and-playing)
- [Controls](#controls)
- [In-game commands](#in-game-commands)
- [Character creation and progression](#character-creation-and-progression)
- [Combat, items, and equipment](#combat-items-and-equipment)
- [World simulation](#world-simulation)
- [Story memory and continuity](#story-memory-and-continuity)
- [Model and application settings](#model-and-application-settings)
- [World packs and lore tools](#world-packs-and-lore-tools)
- [Save data and user files](#save-data-and-user-files)
- [Testing and playtesting](#testing-and-playtesting)
- [Project structure](#project-structure)
- [Known limitations](#known-limitations)
- [Credits and disclaimer](#credits-and-disclaimer)

---

## Project overview

Many AI-driven role-playing experiences let a language model decide almost everything that happens. That can make a story feel open-ended, but it can also lead to inconsistent inventories, invented characters, forgotten quests, impossible actions, and outcomes that change simply because the model describes them differently.

SGM takes a different approach. It uses a conventional game engine for authoritative state and a local large language model (LLM) for interpretation and narration.

| Responsibility | Handled by |
|---|---|
| Understanding the player's intended action | Local model, constrained by a structured action format |
| Deciding whether an action is valid | Python engine |
| Skill checks, dice, combat, and outcomes | Python engine |
| Inventory, equipment, currency, and character statistics | Python engine |
| Quest state, progression, and evolution | Python engine and world rules |
| Locations, travel time, encounters, and world events | Python engine and world data |
| Describing a confirmed result in natural language | Local model |
| Checking narration for unsupported details | SGM's narration audit |
| Saving the authoritative game state | SGM save system |

The model is not the game master in the sense of having unlimited authority. It is a language interface and narrator operating inside rules enforced by the program.

### Project goals

- Run the core story-generation experience locally through Ollama.
- Avoid subscription-based usage limits for ordinary gameplay; practical limits come from the computer and selected model.
- Support detailed story cards and persistent world knowledge.
- Give the player meaningful RPG systems instead of relying entirely on free-form narration.
- Preserve continuity across turns, locations, quests, and long periods of in-game time.
- Make the engine testable without needing to run a language model for every unit test.

---

## Core design

### The engine owns the truth

SGM treats Python state as authoritative. The model cannot independently create an item, award currency, complete a quest, change a character's statistics, introduce a new arrival, or decide that an attack succeeded.

When an action is unsupported by the current scene or game rules, the engine can refuse it before asking the narrator to produce a response. A refused action does not advance the game as though it had succeeded.

Examples of engine-controlled facts include:

- Which characters and creatures are actually present.
- Which exits and destinations are available.
- Which objects can be seen, taken, equipped, or used.
- What the player owns and what is currently equipped.
- Whether a skill check, attack, escape, or other roll succeeds.
- How much time an action or journey takes.
- Which quests are active, completed, or abandoned.
- What happened in the world while the player was away.

### Structured actions, natural-language stories

The model's structured work is kept separate from the final prose. SGM asks the model to interpret the player's words as a constrained action rather than allowing it to return an unrestricted story as the game result. The engine resolves that action, then the narrator describes the result.

This separation is important: the model can choose expressive wording, but it cannot use that wording to rewrite the underlying game state.

### Local-first inference

SGM communicates with an Ollama server. The default Ollama endpoint is `http://localhost:11434`, and the default model is configured as:

```text
hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M
```

The narrator and the structured-action director use the same model by default. They can be configured separately. Running separate models may require additional memory or model swapping, depending on the machine.

The core model calls are local when Ollama is running on the same computer. Optional wiki lookups and research tools can use the internet; see [World packs and lore tools](#world-packs-and-lore-tools).

---

## Features

### Interactive terminal experience

- Full-screen terminal interface built with Textual.
- Plain-terminal mode for a simpler input/output experience.
- Command and action suggestions with Tab completion.
- Menus navigable with the arrow keys and Enter.
- Live model activity and generation progress indicators.
- Dice outcomes and important events displayed in the interface.
- ASCII artwork for locations, character races, and major milestones.
- Theme support that can follow the active Omarchy theme, with an SGM classic palette as a fallback.

### RPG systems

- Character creation with race, class, age, origin, and other world-specific choices.
- Six core abilities: Strength, Dexterity, Constitution, Intelligence, Wisdom, and Charisma.
- Quick builds, standard ability scores, and point-buy character creation.
- Ability increases during character creation.
- Eighteen skills, with proficiency affecting applicable checks.
- Skill selection inferred from the action the player describes.
- Experience, levels, power growth, world-specific ranks, and evolutions.
- Quests, rewards, companions, and party support.
- An eight-slot equipment system.
- Item rarity, weight, shops, prices, and loot rules defined by the active world.

### Story and continuity tools

- Author's Note for narrative tone, pacing, and focus.
- Plot Essentials for persistent background information the narrator should know.
- A private player notebook that is not sent to the model.
- Story-card lookup and research tools.
- A journal containing the engine's record of events.
- Story export to Markdown.
- Undo and retry controls for the most recent turn.
- Advisor skills that can answer questions and suggest possible next steps.

### A world that continues to move

- Travel times based on the active world's map.
- Encounters and events governed by world rules and dice.
- Threats that can target reachable locations.
- Factions and local defenses that influence outcomes.
- Persistent consequences such as damage, changes in local mood, deaths, and people leaving.
- A dated chronicle of world events.
- Save-specific world seeds so that events are stable for a particular save.

---

## How a turn works

A typical action follows this sequence:

```text
Player input
    │
    ▼
Structured action interpretation
    │
    ▼
Action validation
    │
    ├── Unsupported action ──► Refuse before narration
    │
    ▼
Python engine resolution
    │  • Skill checks and dice
    │  • Game-state changes
    │  • Time and world updates
    │  • Combat, quests, items, or travel
    │
    ▼
Narrator generates prose from the confirmed result
    │
    ▼
Narration audit
    │  • Rewrite or remove unsupported sentences
    │
    ▼
Save the resulting turn and state
```

The order is intentional. The narrator receives the result after the engine has decided what happened. It is not asked to invent the result and then trusted to update the game accordingly.

### Narration audit

SGM checks generated narration against the current game facts. Depending on the selected audit mode, it can check for issues such as:

- Invented people, character names, objects, or places.
- Characters or objects appearing when they are not part of the scene.
- Events or arrivals that the engine did not produce.
- Unsupported time skips.
- Repeated narration copied from an earlier turn.
- Internal engine notes or status information leaking into the story.

The default `rules` audit uses code-based checks and does not require a second model judgment call. SGM can retry problematic sentences and remove them when they cannot be repaired.

The audit reduces continuity errors; it is not a guarantee that every model-generated sentence will always be perfect.

---

## Getting started

### Requirements

| Requirement | Details |
|---|---|
| Python | 3.11 or newer |
| Package manager | [uv](https://docs.astral.sh/uv/) |
| Local model runtime | [Ollama](https://ollama.com/) |
| Model | An Ollama-compatible model; SGM's default is Wayfarer-12B Q3_K_M |
| Operating system | The included installation and Ollama tuning scripts are Linux-oriented |

The full-screen application uses Textual. The project dependencies are installed through `uv sync` and include `httpx`, `pyfiglet`, and `textual`.

### 1. Install the prerequisites

Install Python 3.11 or newer, `uv`, and Ollama using their official installation instructions. Make sure the Ollama service is running before starting a game.

- [Python](https://www.python.org/downloads/)
- [uv installation](https://docs.astral.sh/uv/getting-started/installation/)
- [Ollama](https://ollama.com/download)

### 2. Clone the repository

```bash
git clone https://github.com/KFord13/Saga-Game-Master.git
cd Saga-Game-Master
```

### 3. Install Python dependencies

```bash
uv sync
```

This creates the project environment and installs the dependencies declared in `pyproject.toml` and `uv.lock`.

### 4. Download the default model

The default model is set in SGM's configuration. Pull it through Ollama:

```bash
ollama pull hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M
```

Model size, memory use, generation speed, and the context length that works well will vary by hardware. A smaller model or a smaller quantization may be more appropriate for a machine with limited RAM or VRAM. Set `SGM_MODEL` to use a different installed Ollama model.

### 5. Install the `sgm` launcher

```bash
bash scripts/install.sh
```

The installer creates:

- The `sgm` command in `~/.local/bin`.
- An application-launcher entry in `~/.local/share/applications`.
- A configuration file at `~/.config/sgm/env`, if one does not already exist.

The launcher loads `~/.config/sgm/env` before starting the game. If `~/.local/bin` is not on your `PATH`, add it or run the launcher using its full path:

```bash
~/.local/bin/sgm
```

**Important:** The launcher remembers the location of this repository. If you move or rename the project directory, run `bash scripts/install.sh` again.

### 6. Optional: tune Ollama for a larger context

```bash
bash scripts/ollama-tune.sh
```

This optional Linux systemd script enables Ollama flash attention and a `q8_0` KV cache. The configuration is intended to reduce the memory required by a large context window. It writes a system-level Ollama service drop-in, requests administrator privileges, and restarts the Ollama service.

Only use this script if your Ollama installation is managed by the expected systemd service. It is not required to run SGM. The script documents this command to undo the change:

```bash
sudo rm /etc/systemd/system/ollama.service.d/sgm.conf
sudo systemctl daemon-reload
sudo systemctl restart ollama
```

### 7. Start SGM

```bash
sgm
```

To use the simpler terminal interface instead:

```bash
sgm --plain
```

You can also start the application without installing the launcher:

```bash
uv run python -m sgm
```

**Configuration note:** `~/.config/sgm/env` is loaded by the installed `sgm` launcher. Running `uv run python -m sgm` directly does not load that file; use environment variables in the current shell or the `sgm` launcher when you want those saved settings applied.

---

## Starting and playing

When SGM starts, choose a save slot. You can continue an existing adventure or create a new one. During new-game setup, select an installed world pack and follow its character-creation questions.

To see which world packs are installed:

```bash
sgm worlds
```

The repository currently includes the Tensura world pack. Its world-specific rules and story cards are stored under `worlds/tensura/`.

### Do and Say modes

SGM provides two ways to enter a turn:

- **Do:** Describe an action you are attempting. The engine interprets it, checks whether it is possible, and resolves it through the relevant game rules.
- **Say:** Enter the words your character speaks. SGM preserves the player's spoken text as written and asks the narrator to describe the response from the people present.

In the full-screen application, press `Ctrl+T` to switch between Do and Say. In plain-terminal mode, use `/do TEXT` or `/say TEXT`.

### Writing useful actions

Describe one clear action at a time. The engine reads the player's input as one attempted action. Fragments such as `sword` are not treated as a complete action and are refused without advancing time.

For example:

```text
I ask the guild receptionist whether there is work available.
I inspect the notice board for a job that matches my abilities.
I search the room for a hidden entrance.
I try to persuade the guard to let me pass.
```

The game decides the relevant skill from the action's wording. The player does not need to manually select a skill for every check.

---

## Controls

| Control | Action |
|---|---|
| `↑` / `↓` | Move through menu options or suggestions; also recall earlier input where available |
| `Enter` | Confirm a menu choice or submit input |
| `/` | Begin an in-game command |
| `Tab` | Complete commands and choose suggestions |
| `Esc` | Close suggestions, show the story immediately, or jump back to the latest content |
| `Page Up` / `Page Down` | Scroll through the story |
| `Ctrl+T` | Switch between Do and Say modes |
| `F2` | Open model settings |
| `/settings` | Open or change model settings through a command |
| `Ctrl+Q` | Quit the application |
| `Shift` + mouse drag | Select terminal text |

If you prefer normal terminal text selection, set `SGM_MOUSE=off` in the SGM environment file.

---

## In-game commands

Type `/help` while playing to display the command list.

| Command | Description |
|---|---|
| `/help` | Display the available commands. |
| `/say TEXT` | Say the supplied text word for word. |
| `/do TEXT` | Submit an action in Do mode. |
| `/note [TEXT]` | Set or view the Author's Note, which guides tone, pacing, and focus. Use `/note clear` to remove it. |
| `/essentials [TEXT]` | Set or view Plot Essentials, persistent background information for the narrator. |
| `/notes [TEXT]` | Add to or view the player's private notebook. Notebook entries are not sent to the model. |
| `/export` | Export the story to a Markdown file. |
| `/hint` | Show possible next steps and example wording. Does not advance time. |
| `/stats` | Display the full character sheet. |
| `/inventory` | Display equipped items and the backpack. Aliases: `/inv`, `/i`. |
| `/quests` | Display current quests. Alias: `/q`. |
| `/abandon N` | Abandon quest number `N`. |
| `/scene` | Show what currently exists in the scene. |
| `/journal` | Read the game's record of events. |
| `/people` | Review people you have met and their attitudes toward you. |
| `/cards [WORD]` | Count story cards or search them by name. |
| `/card NAME` | Read one story card. |
| `/research NAME` | Look up a name through the configured wiki and add it as a card. |
| `/settings` | View or change model, context, and temperature settings. |
| `/debug` | Show the behind-the-scenes record for the previous turn when debug logging is enabled. |
| `/undo` | Rewind the most recent turn. |
| `/retry` | Rewind and replay the most recent turn with new dice. |
| `/quit` | Return to the save-slot menu. |

### Author's Note, Plot Essentials, and notebook

These three tools have different purposes:

- **Author's Note (`/note`):** A short instruction about how the story should be told, such as tone, pacing, or focus. It is read by the narrator but does not add facts to the world. The configured limit is 300 characters.
- **Plot Essentials (`/essentials`):** Background information the narrator should consistently know. It is supplied as lore, not as proof that a person or location is currently present. The configured limit is 1,500 characters.
- **Notebook (`/notes`):** Personal notes tied to the save. Notebook entries are not included in model prompts.

These texts are stored with the save outside the turn history, so undoing a turn does not erase them.

---

## Character creation and progression

Character creation is driven by the selected world pack. In the included Tensura world, the player can choose from world-defined races, classes, origins, and other character options.

### Abilities and skills

SGM uses six familiar RPG abilities:

- Strength
- Dexterity
- Constitution
- Intelligence
- Wisdom
- Charisma

Character creation supports quick builds, a standard array, and a 27-point point-buy system. Characters also receive an ability increase of `+2` to one ability and `+1` to another. Class training and additional skill choices determine proficiency.

The engine includes eighteen skills. It selects the relevant skill from the player's wording, then applies the character's ability modifier and proficiency when appropriate. A character who is trained in a skill receives the corresponding proficiency benefit.

### Experience and power

Characters can gain experience, level up, increase their power, acquire special skills, and meet world-specific evolution requirements. In Tensura, the world pack uses Existence Value (EP) and associated power ranks.

Evolution requirements are controlled by the world data. The `/stats` character sheet includes an evolution report showing available paths and unmet requirements.

### Naming in Tensura

A player can begin without a personal name. In Tensura, being named by a sufficiently powerful character has significance within the world rules. The player must establish trust and meet the relevant requirements before asking for a name.

The engine validates the name and applies the world-defined consequences. If the character's race has an evolution step that requires naming, the appropriate evolution can follow through the configured naming rules.

### Advisors and hints

Some world skills function as advisors. In Tensura, an advisor such as Raphael can answer questions about the player's situation, quests, possible evolutions, or known characters using the game's available facts.

Advisors can also surface useful next steps. `/hint` exposes suggestions to any character, including the exact kind of wording the player can try. Asking for guidance does not advance the world clock.

---

## Combat, items, and equipment

Combat is resolved by the engine with dice, statistics, equipment, and the active world's power rules. The narrator describes the result after the engine has resolved it.

### Combat basics

- Attacks are resolved against the target's armor class (AC).
- The interface shows the chance to hit before the roll.
- A player can attack, defend, use a potion, equip better gear, or attempt to escape.
- Defending makes the character harder to hit for a limited time.
- Escaping uses an Agility-related check; failure can leave the character taking a hit.
- Power differences matter. In the Tensura power system, each tier of difference changes attack odds and damage substantially.

### Equipment slots

Characters have eight equipment slots:

1. Weapon
2. Offhand
3. Armor
4. Head
5. Hands
6. Feet
7. Amulet
8. Ring

Weapons contribute to attack. Defensive equipment contributes to AC. Items can have a rarity, weight, and world-defined effects. Carried weight is displayed, but weight does not currently slow the player down.

Use `/inventory` to review equipped gear and backpack contents. Use the game's action system to equip, use, take, drop, buy, or sell items where the scene and world rules allow it.

---

## World simulation

SGM's world is not limited to the location currently occupied by the player. The engine tracks travel and can advance events in other places while the player is away.

### Geography and travel

World packs can define a map with regions, places, neighboring locations, and travel times on foot. When both the starting point and destination are on the map, SGM calculates the shortest available route.

Long journeys can take hours or days. Time spent travelling allows the world to advance. Locations not represented on the map use the fallback travel rules defined by the engine.

### Events while away

The world can generate events such as attacks, fires, and festivals. Threats have rules describing their strength, home region, reachable targets, and chance of acting. Locations have their own defenses or can rely on the defense of a ruling faction.

Depending on the result, a location may be repelled from an attack, damaged, or overrun. World-defined outcomes can change the location's condition, mood, background activity, and population. Deaths and departures can be recorded as part of that event.

### Persistent world history

World events use a seed associated with the save, the location, and the in-game day. This makes the history reproducible for that save. Replaying the player's last turn with `/retry` does not reroll what happened in distant locations while the player was away.

Events are recorded in the save's dated chronicle. When the player returns, the scene can reflect what happened during their absence.

---

## Story memory and continuity

SGM uses several layers of information to give the narrator relevant context without asking it to maintain the entire world from free-form conversation alone.

### Scene and game state

The narrator receives engine-built information about the current scene, the people present, the player's inventory, active quests, and other relevant state. These are generated from the saved game rather than inferred from the narrator's previous prose.

### Story cards

World packs include story cards with lore about characters, factions, places, and other subjects. SGM can search the cards and include relevant information in the model context. The `/cards` and `/card` commands make the card collection accessible during play.

### Recent facts and older history

Recent engine-written facts are included in full, while older events are condensed into a day-by-day digest. The amount of history and card information supplied depends on the configured context window.

### Research and wiki references

When online lookup is enabled, SGM can use the configured world wiki to research names and bring relevant information into the story-card collection. Wiki research is optional and uses an internet connection; it is separate from local Ollama inference.

### Player-authored context

The Author's Note, Plot Essentials, and personal notebook serve different purposes. The first two can influence what the narrator knows or how it writes. The notebook is private to the player and is never sent to the model.

---

## Model and application settings

The installed `sgm` launcher reads settings from:

```text
~/.config/sgm/env
```

The installer creates this file the first time it runs. Edit it with a text editor to change the values. For example:

```bash
# Model used to narrate the story and, by default, interpret actions.
export SGM_MODEL="hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M"

# Context size in tokens. Lower this if prompts are too slow or memory is limited.
export SGM_NUM_CTX=8192

# Narrator temperature, from 0 to 2.
export SGM_TEMP=0.8

# Narration audit: rules, strict, names, or off.
export SGM_AUDIT=rules

# Disable automatic online lookups if you want gameplay without wiki requests.
export SGM_ONLINE=off
```

### Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `SGM_MODEL` | `hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M` | Ollama model used by SGM. |
| `SGM_DIRECTOR_MODEL` | Same as `SGM_MODEL` | Optional separate model for structured tasks such as interpreting actions and building scenes. |
| `SGM_DIRECTOR_GPU` | `on` | Set to `off` to run a different director model on the CPU instead of loading it onto the GPU. This can be slower. |
| `SGM_OLLAMA_URL` | `http://localhost:11434` | Ollama API endpoint. |
| `SGM_KEEP_ALIVE` | `30m` | How long Ollama keeps the model loaded between turns. |
| `SGM_NUM_CTX` | `12288` | Context window in tokens. Supported range: 2,048 to 131,072. Actual useful settings depend on model and hardware. |
| `SGM_TEMP` | `0.8` | Narrator temperature, from 0 to 2. |
| `SGM_AUDIT` | `rules` | Narration audit mode: `rules`, `strict`, `names`, or `off`. |
| `SGM_ONLINE` | `on` | Enables online lookup for unknown places and wiki research. Set to `off` to disable online lookup. |
| `SGM_WIKI_DELAY` | `1.0` | Delay between wiki requests, in seconds. |
| `SGM_WIKI_TIMEOUT` | `12` | Wiki request timeout, in seconds. |
| `SGM_DEBUG` | `0` | Set to `1` to write a per-turn debug log. |
| `SGM_DEBUG_FILE` | `~/.local/share/sgm/debug.jsonl` | Debug log path. |
| `SGM_TYPEWRITER` | `on` | Set to `off` to show generated story text immediately instead of typing it out. |
| `SGM_TYPE_SPEED` | `450` | Typewriter speed in characters per second. |
| `SGM_MOUSE` | Default terminal behavior | Set to `off` to make ordinary terminal text selection easier. |
| `SGM_THEME` | `omarchy` | Set to `classic` to use SGM's own classic colors instead of following the active Omarchy theme. |
| `SGM_WORLDS_DIR` | Repository `worlds/` directory | Override the location of world packs. |
| `SGM_SAVE_DIR` | `~/.local/share/sgm/saves` | Override the save directory. |

### Changing settings while playing

Press `F2` in the full-screen application or enter `/settings`. The settings interface supports changing the narrator model, director model, context size, and temperature. Settings can be saved so the installed launcher uses them the next time SGM starts.

The director defaults to the narrator model. If a separate director model is configured, SGM may need to keep or swap more than one model, depending on the GPU and CPU configuration.

### Narration audit modes

| Mode | Behavior |
|---|---|
| `rules` | Default. Uses fast rule-based checks for common continuity problems. |
| `strict` | Runs the rule checks and adds a second model-based judgment pass. This can be slower and may flag acceptable prose. |
| `names` | Checks invented names only. |
| `off` | Disables narration checks and streams narration without the audit. |

The default is `rules` because it avoids an additional model call while still checking important classes of unsupported details.

---

## World packs and lore tools

A world pack contains the rules and lore needed to run an adventure in a particular setting.

### World pack files

World packs are stored in:

```text
worlds/<world-id>/
├── world.json
└── cards.json
```

- **`world.json`** defines the setting's metadata and mechanics, including character options, items, prices, loot, quests, progression, geography, threats, factions, and other world-specific rules.
- **`cards.json`** contains story cards used as reference material for the narrator.

The included pack is:

```text
worlds/tensura/
```

It is configured for *That Time I Got Reincarnated as a Slime* and uses Tensura's world-specific concepts, including Existence Value (EP), naming, race evolution, factions, and locations.

### World-management commands

List installed world packs:

```bash
sgm worlds
```

Import an AI Dungeon story-card export into a world pack:

```bash
sgm import-aid path/to/story-cards.json --world tensura
```

Copy supported world customizations and wiki downloads from an older SGM project directory:

```bash
sgm migrate /path/to/older/Saga-Game-Master
```

Refresh a save slot with the latest cards from its world pack:

```bash
sgm refresh 1
```

Refreshing copies current pack cards into the selected save while retaining researched cards in that save.

### Wiki tools

SGM includes command-line tools for checking a world's wiki connection, downloading pages, linking cards to wiki pages, and reviewing suggested corrections.

```bash
# Test the wiki connection and look up a page.
sgm wiki test tensura "Rimuru Tempest"

# Download and link selected kinds of wiki pages.
sgm wiki sync tensura --kinds character,location,faction --limit 50

# Link an existing card to a specific wiki page.
sgm wiki link tensura "Rimuru Tempest" "Rimuru Tempest"

# Ask the configured local model to fact-check cards against downloaded pages.
sgm wiki verify tensura --only "Rimuru Tempest"

# Review suggested corrections.
sgm wiki review tensura
```

The exact wiki content available depends on the configured world source and its current availability. Research uses the network and should not be confused with the local model's inference requests.

---

## Save data and user files

By default, SGM stores save data outside the Git repository:

| Data | Default location |
|---|---|
| Save slots | `~/.local/share/sgm/saves` |
| Exported stories | `~/.local/share/sgm/exports` |
| Debug log | `~/.local/share/sgm/debug.jsonl` |
| Launcher settings | `~/.config/sgm/env` |
| World packs | `<repository>/worlds/` |

This keeps ordinary saves and personal settings separate from the source code. The repository's `.gitignore` also excludes local databases, debug logs, virtual environments, and other generated or private files.

The `sgm migrate OLD_DIR` command is provided for moving supported world customizations from an older SGM directory. It carries over user-maintained card changes and selected world settings while keeping the newer version's shipped world rules. Save data is stored separately and remains available in the normal save directory.

**Back up important saves and custom world data before making major changes.**

---

## Testing and playtesting

SGM has two different kinds of testing.

### Automated unit tests

Run the test suite with:

```bash
uv run python -m unittest discover -s tests -b
```

The unit tests are designed to run offline. They do not require Ollama or an internet connection. Model behavior is replaced with controlled test doubles where appropriate, and the full-screen interface can be exercised through Textual's test support.

### Model playtests

Playtests run scripted scenarios against a real Ollama model. They are useful for checking how the model interprets player input, how well it follows narration instructions, and how the continuity audit behaves during actual generation.

Run the quick set:

```bash
sgm playtest --quick
```

Run the full scenario set and gold input set:

```bash
sgm playtest
```

Run selected scenarios with another model:

```bash
sgm playtest 5 6 --model MODEL_NAME
```

A separate director model can also be tested:

```bash
sgm playtest 5 6 --model NARRATOR_MODEL --director DIRECTOR_MODEL
```

Playtests write reports under:

```text
playtests/reports/
```

Reports can include step timing, prompt sizes, audit results, action-reading errors, and generated narration samples. Playtests do not modify normal save slots.

For additional options, run:

```bash
sgm playtest --help
```

---

## Project structure

The repository is organized around the game engine, world data, testing, and supporting scripts.

```text
Saga-Game-Master/
├── sgm/
│   ├── engine/             # Authoritative game rules and turn resolution
│   ├── main.py             # Game loop, commands, and save interaction
│   ├── tui.py              # Full-screen Textual interface
│   ├── config.py           # Runtime settings and defaults
│   ├── world.py            # World-pack loading and world data helpers
│   └── ...                 # Character creation, database, narration, wiki, UI, and more
├── worlds/
│   └── tensura/
│       ├── world.json      # Tensura rules and setting data
│       └── cards.json      # Story-card knowledge base
├── scripts/
│   ├── install.sh          # Installs the sgm launcher and desktop entry
│   └── ollama-tune.sh      # Optional Ollama memory/context tuning
├── tests/                  # Offline unit tests and engine checks
├── playtests/              # Scripted model scenarios and reports
├── CHANGELOG.md            # Version history
├── CLAUDE.md               # Architecture and development notes
├── DECISIONS.md            # Project design decisions
├── FABLE_PROMPT.md         # Project build plan and development brief
├── pyproject.toml          # Project metadata and dependencies
├── uv.lock                 # Locked Python dependency versions
└── README.md
```

The engine is split into focused modules for shared turn behavior, progression, combat, social systems, advisors, world simulation, actions, narration, and turn orchestration. The project also keeps an engine golden record so refactoring can be checked against previously expected game decisions.

For a more implementation-focused explanation, see [`CLAUDE.md`](CLAUDE.md). For version-by-version changes, see [`CHANGELOG.md`](CHANGELOG.md).

---

## Known limitations

- **Model and hardware dependent:** Generation speed, memory use, context size, and prose quality depend on the selected model and the computer running Ollama.
- **Text-first experience:** SGM is built around interactive text and terminal output. It is not a visual RPG client and does not provide built-in text-to-speech or image generation.
- **World coverage:** The repository currently includes a Tensura world pack. Other settings require compatible world data and story cards.
- **Optional online research:** Core model inference can run locally, but wiki research and online lookup require network access when enabled.
- **Narration is still generated:** The engine validates important game facts, but language models can still produce awkward or imperfect prose. The audit is a consistency aid, not a guarantee of flawless storytelling.
- **Linux-focused installer scripts:** The provided launcher and Ollama tuning scripts target Linux conventions. The Python application itself depends on a compatible Python environment and working Ollama endpoint.

---

## Credits and disclaimer

SGM is a personal, independently developed software project. It is not affiliated with, endorsed by, or sponsored by the creators, publishers, or rights holders of *That Time I Got Reincarnated as a Slime* or any other referenced fictional property. Names, characters, settings, and related material belong to their respective rights holders. The included Tensura world pack is intended as a fan-made role-playing data pack.

The project uses [Ollama](https://ollama.com/) to run local language models and [Textual](https://textual.textualize.io/) for its full-screen terminal interface. Python dependencies are listed in [`pyproject.toml`](pyproject.toml) and locked in [`uv.lock`](uv.lock).

---

<p align="center">
  <b>SGM: Saga GameMaster</b><br>
  <i>The engine decides what happens. The narrator tells the story.</i>
</p>
