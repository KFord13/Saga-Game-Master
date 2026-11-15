# Playtest: Wayfarer-12B-GGUF:Q3_K_M at 12,288 context (2026-11-15)

SGM 0.10.0. Narrator `hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M`, director `hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M`, temperature 0.8, seed 1, card budget 30,758 characters. Ollama: 7.1 GB loaded, 97% on the GPU.

## Headline

| What | Result |
|---|---|
| Scenarios | 4 (17 turns: 12 narrated, 2 refused, 3 not understood, 0 errors) |
| Failed checks | 2 |
| Average narrated turn | 6.8 s (reading the action 1.8 s, narrating 5.2 s, an NPC's thought 1.1 s) |
| Slowest step | narrating: 5.2 s on average, 10.3 s at worst |
| Narrator prompt size | median 1,751 tokens, largest 2,117 of 12,288 (17%) |
| Prompts cut off by Ollama | 0 turns |
| Narrator speed | 41 tokens a second |
| Audit | 4 rewrites, 0 sentences deleted, 0 plain-text fallbacks |
| Possible inventions | 7 sentences in 6 of 12 narrations (a rough count, not yet verified) |
| Reading the player's text | 64 of 64 action kinds right (100%), 64 fully right (100%), 1.8 s each |

## Scenarios

| Scenario | Turns | Failed checks | Avg turn | Largest prompt | Rewrites | Deleted | Fallbacks | Possible inventions |
|---|---|---|---|---|---|---|---|---|
| 01-bare-noun | 4 | 0 | 3.6 s | 1,727 | 0 | 0 | 0 | 0 |
| 02-missing-things | 5 | 0 | 3.0 s | 1,446 | 0 | 0 | 0 | 0 |
| 06-fight-and-loot | 5 | 0 | 7.4 s | 2,047 | 2 | 0 | 0 | 4 |
| 10-quoted-speech | 3 | 2 | 7.8 s | 2,117 | 2 | 0 | 0 | 3 |

## Failed checks

- `10-quoted-speech` turn 1, `say "Where is the guild?" to the clerk` (narrated): narration_has: wanted ['Where is the guild?'], got "SCENE is the only thing that matters, so describe only what's in it.\n\nThe square bustles with activity, though rain clouds gather overhead. A guild clerk stands by the notice board, while a fruit vend"
- `10-quoted-speech` turn 2, `"Thank you," I tell the clerk.` (narrated): narration_has: wanted ['Thank you'], got '"A pleasure to help," the guild clerk responds with a friendly smile. The morning bustle of the square continues around you both as you stand near the notice board. The fruit vendor calls out prices f'

## Where the time goes

| Step | Calls | Average | Worst | Average prompt | Tokens a second |
|---|---|---|---|---|---|
| reading the action | 13 | 1.8 s | 1.9 s | 925 tokens | 41 |
| narrating | 16 | 3.9 s | 6.1 s | 1,719 tokens | 41 |
| an NPC's thought | 3 | 1.1 s | 1.3 s | 271 tokens | 45 |

## Narrations to read

Dashes in the model's text are shown as hyphens.

### `10-quoted-speech` turn 0: `[The story begins.]`

Engine: 

> You wake up inside a small room in an unfamiliar city. The morning sun is streaming through your window, painting the floor in soft rays of light. Outside, you can hear the sounds of people going about their daily lives - merchants hawking their wares, children playing in the street, and the clatter of horse-drawn carriages passing by.
> Your body feels different somehow, as if it's not quite your own yet. You're dressed in simple, comfortable clothes - a loose-fitting shirt and trousers. A small satchel hangs at your side, containing some basic supplies and a few coins.

Notes: 1 rewrite(s), possible inventions: “You wake up inside a small room in an unfamiliar city.” (room); “Outside, you can hear the sounds of people going about their daily lives - merchants hawking their wares, children playing in the street, and the clatter of horse-drawn carriages passing by.” (people).

Audit problems in the drafts: third person: address the player as 'you', not 'Vine'.

### `06-fight-and-loot` turn 0: `[The story begins.]`

Engine: 

> The tall trees here are ancient and massive, their branches intertwining high above your head. A few beams of sunlight pierce through the canopy, illuminating patches of the forest floor below. The ground beneath your feet is covered in a thick carpet of decaying leaves, creating a soft, quiet surface as you step forward. A faint breeze rustles the leaves overhead, carrying with it the scent of damp earth and moss. In the distance, you can hear the faint chirping of birds and the occasional rustle of small creatures moving through the underbrush. The air feels cool and crisp, and the silence is broken only by the ambient sounds of nature.
> The clearing stretches out before you, with tall trees standing sentinel around its edges. At your feet lies a patch of flattened grass, as if something large has recently passed through this spot. Nearby, gnawed bones rest partially hidden beneath the fallen leaves, their jagged edges catching what little light filters down from above. The ground slopes gently upward to the east, where a narrow path winds its way deeper into the forest.
> You are alone in this clearing, surrounded by the ancient majesty of the forest, with the distant sounds of nature creating an atmosphere that is both serene and unsettling.

Notes: 1 rewrite(s), possible inventions: “In the distance, you can hear the faint chirping of birds and the occasional rustle of small creatures moving through the underbrush.” (birds).

Audit problems in the drafts: third person: address the player as 'you', not 'Vine'.

### `06-fight-and-loot` turn 1: `attack the wild beast`

Engine: [ATTACK] Vine attacks a lone wild beast (95% to hit): d20(8) +2 STR +2 PROF +5 TIER +2 WEAPON = 19 vs AC 12 -> HIT | damage 9 with tier scaling = 27 / [RESULT] a lone wild beast is DEFEATED. / [SOULS] +18 souls (18 gathered). / [XP] +40 XP.

> At 08:05, a gray wolf appears on the path, hostile and crouched, its fur bristling. It charges with surprising speed, snarling. You swing your iron sword, striking it in the side with a resounding thud. The creature yelps as blood sprays from the wound, and it stumbles but keeps coming. It lunges again, teeth bared, aiming for your leg. You slash downward with all your might, and the blade connects, opening a severe gash across its back. The wolf howls in pain and collapses, thrashing in its death throes before going still. The forest falls silent once more, save for your heavy breathing. A fang lies nearby, glinting in the dappled light that filters through the trees.

Notes: 1 rewrite(s), possible inventions: “The creature yelps as blood sprays from the wound, and it stumbles but keeps coming.” (creature).

Audit problems in the drafts: third person: address the player as 'you', not 'Vine'.

### `01-bare-noun` turn 0: `[The story begins.]` (clean)

Engine: 

> Your thoughts are those of a Slime - you have no body, no organs, no thoughts beyond an instinctive drive to absorb magicules and grow. Your amorphous form pulses with life, a swirling mass of identical cells that serve as both neurons and muscles, sustaining your existence without need for sleep or oxygen.
> You drift in the darkness of an underground cave. Water trickles nearby, forming a shallow pool. A smooth flat stone lies nearby, partially submerged. Above you, a low ceiling stretches out into shadow. A narrow tunnel to the north offers escape from this damp confines.

### `01-bare-noun` turn 3: `look around` (clean)

Engine: [LOOK] The character takes in their surroundings.

> From your amorphous slime form, you take in the dimly lit cave. Water drips steadily from above, forming the shallow pool that reflects a faint light from somewhere unseen. A smooth flat stone partially submerged in the water catches your attention, its surface seeming almost inviting despite the damp conditions. The low ceiling looms overhead, its jagged edges creating an oppressive atmosphere. To the north, a narrow tunnel stretches into darkness, promising escape from this confined space.
> The dampness of the cave permeates your form, causing a faint tingling as moisture interacts with your amorphous body. The sound of dripping water echoes softly in the enclosed space, mixing with the faint rustle of your form as you observe your surroundings. The stone walls surrounding you feel cold and unyielding, their rough texture visible even in the low light. The pool's surface ripples slightly, distorting the reflections of the cave's entrance and the ceiling above.
