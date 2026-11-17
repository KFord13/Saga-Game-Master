# Playtest: Wayfarer-12B-GGUF:Q3_K_M at 12,288 context (2026-11-17)

SGM 0.14.0. Narrator `hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M`, director `hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M`, temperature 0.8, seed 1, card budget 30,758 characters. Ollama: 7.1 GB loaded, 97% on the GPU.

## Headline

| What | Result |
|---|---|
| Scenarios | 4 (18 turns: 13 narrated, 2 refused, 3 not understood, 0 errors) |
| Failed checks | 0 |
| Average narrated turn | 7.4 s (reading the action 1.9 s, narrating 5.6 s, an NPC's thought 1.2 s) |
| Slowest step | narrating: 5.6 s on average, 15.2 s at worst |
| Narrator prompt size | median 1,720 tokens, largest 2,816 of 12,288 (22%) |
| Prompts cut off by Ollama | 0 turns |
| Narrator speed | 38 tokens a second |
| Audit | 6 rewrites, 2 sentences deleted, 0 plain-text fallbacks |
| Caught in drafts | 2 invented people or places, 0 copied old sentences, 9 copied notes, 0 unrolled arrivals |
| Invented people or places left | 0 sentences in 0 of 13 narrations the player saw |
| Reading the player's text | 14 of 15 action kinds right (93%), 14 fully right (93%), 1.8 s each |

## Scenarios

| Scenario | Turns | Failed checks | Avg turn | Largest prompt | Rewrites | Deleted | Fallbacks | Inventions left |
|---|---|---|---|---|---|---|---|---|
| 01-bare-noun | 4 | 0 | 5.3 s | 1,604 | 2 | 0 | 0 | 0 |
| 02-missing-things | 5 | 0 | 2.8 s | 1,432 | 0 | 0 | 0 | 0 |
| 06-fight-and-loot | 5 | 0 | 5.7 s | 1,799 | 1 | 0 | 0 | 0 |
| 10-quoted-speech | 4 | 0 | 10.5 s | 2,816 | 3 | 2 | 0 | 0 |

## Where the time goes

| Step | Calls | Average | Worst | Average prompt | Tokens a second |
|---|---|---|---|---|---|
| reading the action | 14 | 1.9 s | 2.1 s | 953 tokens | 38 |
| narrating | 19 | 3.8 s | 7.6 s | 1,773 tokens | 38 |
| an NPC's thought | 4 | 1.2 s | 1.4 s | 261 tokens | 42 |

## Player inputs that were read wrong (gold set)

- `what can i do` (cave): read as **check**, wanted unclear

## Narrations to read

Dashes in the model's text are shown as hyphens.

### `10-quoted-speech` turn 0: `[The story begins.]`

Engine: 

> Kingdom of Blumund. A small square in Blumund's capital. A market stall stands under a striped awning, and the guild hall's notice board hangs by its door. A stone well is nearby. You notice the market stall, the guild hall notice board, an empty wooden crate and a fruit vendor nearby. The guild clerk inside the hall has never met you. The fruit vendor has never met you either. You observe vendors calling out their prices and shoppers drifting between the stalls.

Notes: 2 rewrite(s), 2 sentence(s) deleted.

Audit problems in the drafts: copied the game's notes: tell the story, never repeat headers, stats or rules; third person: address the player as 'you', not 'Vine'.

### `01-bare-noun` turn 0: `[The story begins.]`

Engine: 

> As an amorphous, shapeless Slime, you begin your existence at the dawn of your journey.
> The world around you feels strange and unfamiliar, but instinctively, you know this is where you belong. Your body is soft and gelatinous, capable of easily changing shape as you learn to navigate this harsh wilderness.
> The damp cave provides a dimly lit haven, its walls slick with moisture that seeps down into the shallow pool below. A narrow tunnel leads to the north, promising untold adventures beyond the confines of this chamber.

Notes: 2 rewrite(s).

Audit problems in the drafts: copied the game's notes: tell the story, never repeat headers, stats or rules; invented people or place: 'monsters' is not in the SCENE.

### `06-fight-and-loot` turn 4: `take the fang`

Engine: [TAKE] Vine picks up the fang. It is now in the inventory.

> Standing in the small clearing surrounded by tall, old trees, you pick up the sharp fang left behind by the dying wolf. The fang is warm from the creature's blood, its edges still sharp and deadly. As you grip it tightly, your inventory now contains two fangs - one from a wild beast, another from a gray wolf.

Notes: 1 rewrite(s).

Audit problems in the drafts: copied the game's notes: tell the story, never repeat headers, stats or rules.

### `01-bare-noun` turn 3: `look around` (clean)

Engine: [LOOK] The character takes in their surroundings.

> A dimly lit cave greets you with a low ceiling and damp walls, where water drips steadily into a shallow pool at its center. The air feels cool and humid, clinging to your gelatinous form as you observe your newfound awareness. Your shapeless body undulates slightly, adapting instinctively to the environment around you. Through the narrow tunnel to the north, darkness stretches into unknown depths, beckoning with promises of adventure.

### `02-missing-things` turn 0: `[The story begins.]` (clean)

Engine: 

> Your eyelids spring open as consciousness floods into your mind. You are lying on a damp, stone floor, surrounded by cold walls. A thin stream of water trickles down the walls nearby, forming a shallow pool that reflects the dim light filtering in from above. The air is musty and heavy with dampness.
> The cave's ceiling is low, forcing you to crouch if you wish to stand fully upright. In one corner, a flat stone lies forgotten, its surface smooth from years of water flow. To your north, a narrow tunnel disappears into darkness, promising an escape from this cramped space.
