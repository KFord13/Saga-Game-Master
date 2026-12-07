# Decisions (the owner's choices)

Answered by the owner on 2026-11-15, in Phase 0 of FABLE_PROMPT.md. Every later phase reads this file
before it plans. Only the owner changes a decision; when he does, update the entry and its date.

## Game and lore

| # | Question | Decision | What it means |
|---|---|---|---|
| D1 | Story point (`canon_cutoff`) | **Latest canon, no cutoff** | world.json `canon_cutoff` stays "latest canon". Anything published may appear in the game, and Phase 9 may fact-check against the whole wiki with no spoiler filter. |
| D2 | Can named canon characters die? | **Yes, by real power rules** | In world events and fights (Phase 5), a named character can die, but only to something well above their own power tier. Deaths belong to one save (its dead list); cards.json is never changed by a death. |
| D3 | Harshness | **Both on by default for Tensura** | Phase 6 builds lasting injuries (healed by days of rest or a healer) and real skill limits (a magicule pool; empty pool means the skill is refused), switched on in the Tensura world pack. Worlds without the keys behave as before. |
| D4 | Follow the Omarchy theme? | **Yes** | Phase 8 maps the active Omarchy theme's colors onto the app and follows theme changes while it runs. Falls back to today's colors when no theme is found. |
| D5 | Download extra models to test? | **Yes, up to 2** | Phase 4 may pull up to two extra models (about 5 to 8 GB each; 504 GB were free on 2026-11-15). Say the name and size before each pull. Never delete a model without asking. |
| D6 | Fact-check cards with Claude? | **Yes, all the important cards** | Phase 9: Claude checks the core cast, the start places and the main factions (likely 100 or more cards) against the downloaded wiki pages and writes proposals. The owner still reviews every change in `sgm wiki review`. It uses a lot of his Claude plan: say how many cards before each batch. |
| D7 | Dragon Ball Super | **Not yet** | Phase 11 does not start until the owner says go. |

## Files and setup (done in Phase 0)

- `graphify-out/`: deleted, the owner's choice. It is also listed in `.gitignore`, so a rebuilt one is
  never committed.
- `Anime World_ That Time I Got Reincarnated As A Slime.json`: stays in the project folder, out of git
  (`.gitignore`). It is the only copy of that export, so never delete or move it.
- `worlds/*/world.json.bak-*`: skipped by git; the files stay on disk.
- The `sgm` command and the app-launcher entry: reinstalled with `scripts/install.sh` so they point at
  this folder. They pointed at `sgm-v05`, which no longer exists.
- Model setup in `~/.config/sgm/env`: Wayfarer-12B Q3_K_M as narrator and director at 12,288 context.
  It was qwen3:8b as narrator, Wayfarer as director, 8,000 context. The old file is kept as
  `~/.config/sgm/env.bak-20261115-015342`. Phase 1 measures this setup as the baseline.

## D8. Context size: 12,288 stays (2026-11-15)
The owner chose more lore over speed: "so that the story can feel more realistic and it'll stay consistent."
Measured in Phase 1 on the same scenarios: 12,288 is 97% GPU, 41 tokens a second, 7.4 s per narrated turn,
room for 30,758 characters of story cards; 8,192 is 100% GPU, 49 tokens a second, 6.1 s per turn, room for
16,422 characters. No prompt was cut at either size.

## The RPG update (asked 2026-11-17)
The owner asked for a more RPG-like game in the spirit of Baldur's Gate 3: ASCII art and effects, deeper stats and
inventory, a little more character customization (including starting with no name), a starting quest unique to each
starting place, Raphael working as a personal game narrator, and evolutions that work like in the anime.

| # | Question | Decision |
|---|---|---|
| D9 | How deep the stats go | **Full BG3-style:** point-buy (27 points, 8 to 15) plus +2/+1 where you like, 18 skills with proficiencies from your class, the engine picks the skill from what you type (no model time), saving throws on the sheet. |
| D10 | Who names a nameless player | **The namer chooses:** the model suggests a name in the namer's voice; the engine only takes a real, new name (else world.json `naming.names`). |
| D11 | Weight and carry limit | **Show weight, no penalty.** |
| D12 | ASCII art | **Rich:** a picture of each new place, the race portrait on the character sheet, big art for evolution, naming, level up, quests and death, plus effects. |

Needs owner review: the 18 starting jobs in world.json `start_quests` (lore placement is the owner's call; Rigurd and Fuze have no power on their cards, so the jobs give them 30,000 and 60,000 EP), and the spare names in world.json `naming.names` (used when the namer's suggestion is not a real new name).

## Open points (not decided yet)

- Model (Phase 4, 2026-11-17): the recommendation is to keep Wayfarer-12B Q3_K_M as narrator and director
  (playtests/reports/2026-11-17-models.md); nothing was changed. Wayfarer-2-12B and Muse-12B (6.1 GB each)
  were downloaded for the test; the owner decides whether to keep or delete them.
- With "latest canon" as the story point, no canon event lies after the cutoff, so Phase 5's optional
  canon timeline has nothing to seed for Tensura. Confirm with the owner in Phase 5.
- Geography, threats and factions for Tensura (Phase 5) will be marked "needs owner review" here.

## Needs owner review: the world map (Phase 5, 2026-12-07)
The owner chose realistic travel on foot (hours inside a region, days between nearby countries, weeks across
the continent). Claude placed the places from what their story cards say (world.json `geography`); the
placement and the hours are the owner's call. Each route goes both ways; a longer trip follows the shortest
route.

| Region | Places |
|---|---|
| Jura Forest | Capital City Tempest, The Labyrinth, The Great Jura Forest |
| Western Nations | Kingdom of Blumund, Kingdom of Farmenas, Kingdom of Ingrassia |
| Holy Empire | Holy Empire of Rubiros |
| Dwargon | The Armed Nation of Dwargon |
| Eastern Empire | The Eastern Empire |
| Eastern Lands | Sorcerer’s Dynasty Sarion |
| Demon Lord Lands | Beast Kingdom Eurazania, The City of the Forgotten Dragon |

| Route | Hours |
|---|---|
| Tempest to The Labyrinth | 1 |
| Tempest to The Great Jura Forest | 3 |
| Tempest to Blumund | 48 (2 days) |
| Tempest to Dwargon | 72 (3 days) |
| Blumund to Farmenas | 48 |
| Farmenas to Dwargon | 96 |
| Farmenas to Ingrassia | 120 |
| Ingrassia to the Holy Empire | 168 |
| Dwargon to the Eastern Empire | 240 (across the Canaat Mountains) |
| The Eastern Empire to Sarion | 192 |
| The Great Jura Forest to Eurazania | 120 |
| The Great Jura Forest to Sarion | 168 |
| Eurazania to the City of the Forgotten Dragon | 120 |

Least sure: where Sarion and the City of the Forgotten Dragon lie (their cards say nothing about it).
Not on the map, so travel there still takes 4 hours: Golden City El Dorado (another continent), The Frost
Palace (the Ice Continent), The Star Palace (another world), Demon Capital (no known place), Wild and
"You don't know..". Open question: should these be reachable only by special means (a ship, a gate, a skill)?
