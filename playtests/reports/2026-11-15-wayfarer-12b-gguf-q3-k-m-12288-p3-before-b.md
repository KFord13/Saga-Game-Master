# Playtest: Wayfarer-12B-GGUF:Q3_K_M at 12,288 context (2026-11-15)

SGM 0.11.0. Narrator `hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M`, director `hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M`, temperature 0.8, seed 1, card budget 30,758 characters. Ollama: 7.1 GB loaded, 97% on the GPU.

## Headline

| What | Result |
|---|---|
| Scenarios | 5 (20 turns: 20 narrated, 0 refused, 0 not understood, 0 errors) |
| Failed checks | 0 (plus 2 known gaps: rules that are not built yet) |
| Average narrated turn | 9.6 s (reading the action 2.0 s, narrating 6.6 s, an NPC's thought 1.2 s, building a scene 6.5 s, writing a quest 2.5 s) |
| Slowest step | narrating: 6.6 s on average, 21.8 s at worst |
| Narrator prompt size | median 2,314 tokens, largest 8,166 of 12,288 (66%) |
| Prompts cut off by Ollama | 0 turns |
| Narrator speed | 39 tokens a second |
| Audit | 7 rewrites, 0 sentences deleted, 0 plain-text fallbacks |
| Possible inventions | 17 sentences in 8 of 20 narrations (a rough count, not yet verified) |

## Scenarios

| Scenario | Turns | Failed checks | Avg turn | Largest prompt | Rewrites | Deleted | Fallbacks | Possible inventions |
|---|---|---|---|---|---|---|---|---|
| 07-quest | 4 | 0 | 11.6 s | 3,098 | 2 | 0 | 0 | 3 |
| 08-leave-and-return | 4 | 0 | 14.3 s | 2,646 | 3 | 0 | 0 | 8 |
| 09-predator | 4 | 0 | 5.9 s | 2,085 | 1 | 0 | 0 | 1 |
| 10-quoted-speech | 4 | 0 | 7.0 s | 2,430 | 1 | 0 | 0 | 2 |
| 11-lore-heavy | 4 | 0 | 9.4 s | 8,166 | 0 | 0 | 0 | 3 |

## Known gaps (rules that are not built yet)

- `09-predator` turn 2, `use predator on the house` (narrated): Phase 6 (Predator has no rule yet): outcome: wanted 'refused', got 'narrated'
- `09-predator` turn 2, `use predator on the house` (narrated): Phase 6 (Predator has no rule yet): minutes: wanted 0, got 10

## Where the time goes

| Step | Calls | Average | Worst | Average prompt | Tokens a second |
|---|---|---|---|---|---|
| reading the action | 15 | 2.0 s | 2.2 s | 988 tokens | 38 |
| narrating | 27 | 4.9 s | 12.2 s | 2,606 tokens | 39 |
| an NPC's thought | 5 | 1.2 s | 1.6 s | 311 tokens | 43 |
| building a scene | 3 | 6.5 s | 8.7 s | 510 tokens | 41 |
| writing a quest | 1 | 2.5 s | 2.5 s | 303 tokens | 40 |

## Narrations to read

Dashes in the model's text are shown as hyphens.

### `08-leave-and-return` turn 1: `go to The Great Jura Forest`

Engine: [TRAVEL] Vine goes to The Great Jura Forest (0h 30m).

> YOU ARE TRAVELING TO THE GREAT JURA FOREST.
> You are a young man standing in the quiet morning square of Blumund's capital. The guild hall looms before you, its notice board blank today. Around you, the fruit vendor arranges their wares at a nearby market stall, while a guild clerk tends to some paperwork inside. An empty wooden crate sits forgotten by the well.
> The sun is just rising, casting long shadows across the square. A cool breeze rustles through the trees, carrying with it the scent of fresh bread from a nearby bakery. The streets are quiet at this early hour, only a few early risers going about their business.

Notes: 1 rewrite(s), possible inventions: “You are a young man standing in the quiet morning square of Blumund's capital.” (man); “The guild hall looms before you, its notice board blank today.” (hall); “Around you, the fruit vendor arranges their wares at a nearby market stall, while a guild clerk tends to some paperwork inside.” (vendor); “The sun is just rising, casting long shadows across the square.” (square); “The streets are quiet at this early hour, only a few early risers going about their business.” (streets).

Audit problems in the drafts: third person: address the player as 'you', not 'Vine'.

### `07-quest` turn 3: `attack floor bosses`

Engine: [ATTACK] Vine attacks floor bosses (95% to hit): d20(8) +2 STR +2 PROF +5 TIER +2 WEAPON = 19 vs AC 12 -> HIT | damage 12 with tier scaling = 36 / [RESULT] floor bosses is DEFEATED. / [SOULS] +20 souls (20 gathered). / [XP] +40 XP.

> A ghostly, skeletal figure materializes beside you, its hollow eyes glowing faintly in the dim light. "Welcome, adventurer," it intones in a resonant voice that seems to come from everywhere at once. "I am Adalmann, Guardian of the 70th floor. Your battle with the floor bosses was... impressive."
> The figure pauses, regarding you with an expression that's difficult to read on its bony features. "Your skills are certainly promising, young one. Perhaps we shall meet again under more... pleasant circumstances." With that, it fades away, leaving only a faint echo of its words lingering in the air.

Notes: 2 rewrite(s), possible inventions: “A ghostly, skeletal figure materializes beside you, its hollow eyes glowing faintly in the dim light.” (figure); “The figure pauses, regarding you with an expression that's difficult to read on its bony features.” (figure).

Audit problems in the drafts: third person: address the player as 'you', not 'Vine'.

### `08-leave-and-return` turn 0: `[The story begins.]`

Engine: 

> Kingdom of Blumund. A small square in Blumund's capital. The guild hall stands before you, its notice board blank today. A fruit vendor arranges their wares at a nearby market stall, while a guild clerk tends to some paperwork inside. An empty wooden crate sits forgotten by the well.
> The sun is just rising, casting long shadows across the square. A cool breeze rustles through the trees, carrying with it the scent of fresh bread from a nearby bakery. The streets are quiet at this early hour, only a few early risers going about their business.

Notes: 2 rewrite(s), possible inventions: “The streets are quiet at this early hour, only a few early risers going about their business.” (streets).

Audit problems in the drafts: third person: address the player as 'you', not 'Vine'.

### `07-quest` turn 0: `[The story begins.]` (clean)

Engine: 

> Kingdom of Blumund. A small square in Blumund's capital. You stand near a stone well with a bucket of fresh water beside it. A guild hall notice board hangs on its wall, while a market stall is set up nearby under a striped awning. The north road leads to the Great Jura Forest.
> The morning air is cool and crisp. The guild clerk inside the hall is organizing some papers while the fruit vendor arranges their produce at the stall. No mechanical event occurs.

### `07-quest` turn 1: `ask for work` (clean)

Engine: [QUEST] New quest: 'Dungeon Delver' from guild receptionist: Explore the Labyrinth and defeat the floor bosses to earn rewards and experience points. Return to the guild with proof of your achievements to claim your rewards.  Go to The Labyrinth.

> It's a fine morning in Blumund. The guild clerk inside the hall pauses his work at the counter and looks up, clearly hearing your request for work. He adjusts his glasses and says, "We've got a quest available - the Labyrinth exploration mission. You'll need to head north to reach it though."
> The fruit vendor glances briefly from his stall, where he's arranging fresh produce. He doesn't seem particularly interested in your conversation with the clerk, focusing instead on organizing his wares. The notice board by the guild hall remains unchanged, still displaying the same quests as before.
