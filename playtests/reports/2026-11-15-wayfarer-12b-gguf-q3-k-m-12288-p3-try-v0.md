# Playtest: Wayfarer-12B-GGUF:Q3_K_M at 12,288 context (2026-11-15)

SGM 0.11.0. Narrator `hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M`, director `hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M`, temperature 0.8, seed 1, card budget 30,758 characters. Ollama: 7.1 GB loaded, 97% on the GPU.

## Headline

| What | Result |
|---|---|
| Scenarios | 5 (21 turns: 18 narrated, 2 refused, 1 not understood, 0 errors) |
| Failed checks | 0 |
| Average narrated turn | 10.4 s (reading the action 1.9 s, narrating 6.9 s, an NPC's thought 0.8 s, building a scene 6.6 s, writing a quest 2.1 s) |
| Slowest step | narrating: 6.9 s on average, 14.3 s at worst |
| Narrator prompt size | median 2,243 tokens, largest 4,386 of 12,288 (35%) |
| Prompts cut off by Ollama | 0 turns |
| Narrator speed | 41 tokens a second |
| Audit | 11 rewrites, 4 sentences deleted, 0 plain-text fallbacks |
| Possible inventions | 10 sentences in 5 of 18 narrations (a rough count, not yet verified) |

## Scenarios

| Scenario | Turns | Failed checks | Avg turn | Largest prompt | Rewrites | Deleted | Fallbacks | Possible inventions |
|---|---|---|---|---|---|---|---|---|
| 02-missing-things | 5 | 0 | 2.5 s | 1,443 | 0 | 0 | 0 | 0 |
| 05-city-arrival | 4 | 0 | 11.3 s | 3,746 | 2 | 1 | 0 | 0 |
| 07-quest | 4 | 0 | 10.9 s | 3,649 | 4 | 2 | 0 | 5 |
| 08-leave-and-return | 4 | 0 | 14.8 s | 2,790 | 4 | 1 | 0 | 1 |
| 10-quoted-speech | 4 | 0 | 8.2 s | 4,386 | 1 | 0 | 0 | 4 |

## Where the time goes

| Step | Calls | Average | Worst | Average prompt | Tokens a second |
|---|---|---|---|---|---|
| reading the action | 16 | 1.9 s | 2.1 s | 1,027 tokens | 41 |
| narrating | 29 | 4.3 s | 7.2 s | 2,427 tokens | 41 |
| an NPC's thought | 3 | 0.8 s | 0.8 s | 231 tokens | 45 |
| building a scene | 5 | 6.6 s | 8.2 s | 487 tokens | 44 |
| writing a quest | 1 | 2.1 s | 2.1 s | 303 tokens | 45 |

## Narrations to read

Dashes in the model's text are shown as hyphens.

### `07-quest` turn 0: `[The story begins.]`

Engine: 

> Blumund is a small human nation with a population of 1.5 million, mostly consisting of rural villages supervised by appointed nobles. The capital, Londo, is one of the few notable symbols of the land, with its streets lined with simple stone buildings and not many tall structures besides the royal castle. The kingdom borders the Jura-Tempest Federation to the north and Farmenas (formerly Falmuth) to the south. Your class is Swordsmen. You stand in a small square in Blumund's capital. A market stall is set up under a striped awning nearby, its wares visible but not described here. The guild hall's notice board hangs by its door. Around you, vendors call out prices and shoppers drift between the stalls. Adventure parties trade stories nearby, their voices blending into the bustle of the marketplace.

Notes: 2 rewrite(s), 2 sentence(s) deleted, possible inventions: “The capital, Londo, is one of the few notable symbols of the land, with its streets lined with simple stone buildings and not many tall structures besides the royal castle.” (buildings); “Around you, vendors call out prices and shoppers drift between the stalls.” (shoppers); “Adventure parties trade stories nearby, their voices blending into the bustle of the marketplace.” (bustle).

Audit problems in the drafts: third person: address the player as 'you', not 'Vine'; invented people or place: 'room' is not in the SCENE; copied the game's notes: tell the story, never repeat headers, stats or rules.

### `07-quest` turn 1: `ask for work`

Engine: [QUEST] New quest: 'Dungeon Delver' from guild receptionist: Explore the Labyrinth and defeat the floor bosses to earn rewards and experience points. Return to the guild with proof of your achievements to claim your rewards.  Go to The Labyrinth.

> At a small marketplace in Blumund's capital, you stand in a square buzzing with life. The guild hall looms nearby, its notice board hanging prominently by the door. Around you, vendors hawk their wares and adventurers exchange tales of daring exploits.
> The guild receptionist offers you a new quest: Dungeon Delver. She explains that the Labyrinth is a dangerous place, crawling with monsters. You'll need to prove your mettle by facing its floor bosses and bringing back proof of your achievements for rewards.

Notes: 2 rewrite(s), possible inventions: “Around you, vendors hawk their wares and adventurers exchange tales of daring exploits.” (adventurers); “She explains that the Labyrinth is a dangerous place, crawling with monsters.” (monsters).

Audit problems in the drafts: copied the game's notes: tell the story, never repeat headers, stats or rules; repeats an earlier narration word for word: describe this moment in new words; third person: address the player as 'you', not 'Vine'.

### `08-leave-and-return` turn 0: `[The story begins.]`

Engine: 

> You stand in a small square in Blumund's capital. Around you, vendors call out prices and shoppers drift between the stalls. A guild hall notice board hangs by its door, while a market stall offers various items under a striped awning. Nearby is a stone well, with an empty wooden crate beside it. The north road leads to the Great Jura Forest, while the tavern door offers an alternative exit. The morning sun casts long shadows across the square as the day begins.

Notes: 2 rewrite(s), 1 sentence(s) deleted, possible inventions: “Around you, vendors call out prices and shoppers drift between the stalls.” (shoppers).

Audit problems in the drafts: third person: address the player as 'you', not 'Vine'; copied the game's notes: tell the story, never repeat headers, stats or rules.

### `02-missing-things` turn 0: `[The story begins.]` (clean)

Engine: 

> At 8 am on Day 1, you find yourself in a damp cave with a low ceiling. A thin trickle of water runs along the stone and gathers in a shallow pool. The stone walls are cold and unyielding, while the dim light from outside barely penetrates the darkness. Your feet rest on a smooth, flat stone near the edge of the shallow pool, which reflects faintly in the low light.
> The air is still and heavy, carrying with it the scent of damp earth and moss. A narrow tunnel leads northward, its entrance shrouded in shadows. The silence is broken only by the gentle sound of water dripping into the pool.

### `02-missing-things` turn 4: `take the flat stone` (clean)

Engine: [TAKE] Vine picks up the flat stone. It is now in the inventory.

> The flat stone fits comfortably in your hand. The cave feels slightly colder without it on the ground. Water continues to drip steadily into the pool, and the narrow tunnel to the north remains dark and inviting.
