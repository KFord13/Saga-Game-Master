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

## The living world (asked 2026-12-07, Phase 5)

| # | Question | Decision |
|---|---|---|
| D13 | Which threats Tensura gets | **Generic and canon:** generic threats in each region plus one or two canon forces from the cards, with power from the cards. Marked for review below. |
| D14 | Factions and defense | **From the cards:** who rules each map place comes from the cards; a place's defense is its strongest known defender's EP, so Tempest is close to untouchable. |
| D15 | How often a threat strikes | **About once a season** (a 1.1% chance a day for each threat and each place it can reach). |
| D16 | The optional canon timeline | **Skipped.** With "latest canon" (D1) nothing in the story lies ahead of the start. Revisit for a world with a cutoff. |

Needs owner review: the 18 starting jobs in world.json `start_quests` (lore placement is the owner's call; Rigurd and Fuze have no power on their cards, so the jobs give them 30,000 and 60,000 EP), and the spare names in world.json `naming.names` (used when the namer's suggestion is not a real new name).

## Open points (not decided yet)

- Model (Phase 4, 2026-11-17): the recommendation is to keep Wayfarer-12B Q3_K_M as narrator and director
  (playtests/reports/2026-11-17-models.md); nothing was changed. Wayfarer-2-12B and Muse-12B (6.1 GB each)
  were downloaded for the test; the owner decides whether to keep or delete them.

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

## Needs owner review: threats and factions (Phase 5 part 3, 2026-12-07)
Claude filled these from the cards (world.json `factions`, `threats`, `attack_outcomes`). The attack roll is
d20 plus 5 for each power tier (x3 EP) the threat has over the defense: under 11 driven off, under 20 hit hard,
20 or more overrun.

| Faction | Places | Defense (EP) | From |
|---|---|---|---|
| Jura Tempest Federation | Tempest, The Labyrinth, The Great Jura Forest | 171,157,789 | Rimuru |
| (the forest's own value) | The Great Jura Forest | 100,000 | no number on the cards: the dryads and the forest's people, A rank |
| Kingdom of Blumund | Blumund | 10,000 | "relies on adventurers and cooperation with Tempest" |
| Kingdom of Farmenas | Farmenas | 10,000 | "Military: Weak/Eliminated", but a Tempest vassal |
| Kingdom of Ingrassia | Ingrassia | 100,000 | no number on the cards: a walled western power |
| Western Holy Church | Holy Empire of Rubiros | 5,000,000 | Luminous Valentine |
| Armed Nation of Dwargon | Dwargon | 1,000,000 | Gazel Dwargo |
| Eastern Empire | The Eastern Empire | 74,350,087 | Velgrynd (co-leader on the card) |
| Sorcerer's Dynasty Sarion | Sarion | 1,900,000 | Elmesia |
| Beast Kingdom Eurazania | Eurazania | 2,773,537 | Carrion |
| Dragon Faithful | The City of the Forgotten Dragon | 2,500,000 | Middray (Milim is usually away) |

| Threat | Power (EP) | Strikes | What usually happens |
|---|---|---|---|
| magic beasts from the deep forest | 30,000 | The Great Jura Forest, Blumund | the forest drives them off 75% of the time; Blumund is hit hard or overrun 75% of the time |
| a bandit gang | 10,000 | the Western Nations (Blumund, Farmenas, Ingrassia) | Blumund and Farmenas: half driven off, half hit hard; Ingrassia always drives them off |
| a wyvern flock from the Canaat Mountains | 30,000 | Dwargon, Farmenas, the Eastern Empire | Farmenas is hit hard or overrun 75% of the time; the others always drive them off |
| monster swarms from the wastes | 100,000 | Eurazania, the City of the Forgotten Dragon, Sarion | always driven off |
| Insectar raiders of Zelanus's army (canon) | 2,000,000 | The Labyrinth, Tempest, Dwargon | Dwargon is hit hard or overrun 75% of the time; Tempest always wins |
| a vanguard of Heaven's Army angels (canon) | 10,000,000 | Rubiros, the Eastern Empire, Tempest | Rubiros: half driven off, 45% hit hard, 5% overrun; the others always win |

Least sure: the canon threats' targets and power (no card gives a raiding force's EP), and whether the Eastern
Empire should still have Velgrynd at home in latest canon. Deaths per attack: driven off 0 to 2, hit hard 3 to
20, overrun 30 to 300. Open: Tensura's old event table still has "was attacked by monsters" (an attack with no
cause) next to the real threats. Keep it, or remove it?
