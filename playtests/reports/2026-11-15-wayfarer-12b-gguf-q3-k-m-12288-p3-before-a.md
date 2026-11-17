# Playtest: Wayfarer-12B-GGUF:Q3_K_M at 12,288 context (2026-11-15)

SGM 0.11.0. Narrator `hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M`, director `hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M`, temperature 0.8, seed 1, card budget 30,758 characters. Ollama: 7.1 GB loaded, 97% on the GPU.

## Headline

| What | Result |
|---|---|
| Scenarios | 6 (26 turns: 18 narrated, 5 refused, 3 not understood, 0 errors) |
| Failed checks | 0 |
| Average narrated turn | 8.6 s (reading the action 1.9 s, narrating 6.2 s, an NPC's thought 1.5 s, building a scene 7.8 s) |
| Slowest step | building a scene: 7.8 s on average, 8.4 s at worst |
| Narrator prompt size | median 1,536 tokens, largest 4,187 of 12,288 (34%) |
| Prompts cut off by Ollama | 0 turns |
| Narrator speed | 40 tokens a second |
| Audit | 7 rewrites, 0 sentences deleted, 0 plain-text fallbacks |
| Possible inventions | 6 sentences in 5 of 18 narrations (a rough count, not yet verified) |

## Scenarios

| Scenario | Turns | Failed checks | Avg turn | Largest prompt | Rewrites | Deleted | Fallbacks | Possible inventions |
|---|---|---|---|---|---|---|---|---|
| 01-bare-noun | 4 | 0 | 5.2 s | 1,626 | 2 | 0 | 0 | 1 |
| 02-missing-things | 5 | 0 | 4.8 s | 1,387 | 2 | 0 | 0 | 0 |
| 03-absent-canon | 5 | 0 | 3.4 s | 1,402 | 0 | 0 | 0 | 0 |
| 04-punch-rimuru | 3 | 0 | 7.1 s | 2,472 | 0 | 0 | 0 | 0 |
| 05-city-arrival | 4 | 0 | 15.0 s | 4,187 | 2 | 0 | 0 | 4 |
| 06-fight-and-loot | 5 | 0 | 5.5 s | 1,924 | 1 | 0 | 0 | 1 |

## Where the time goes

| Step | Calls | Average | Worst | Average prompt | Tokens a second |
|---|---|---|---|---|---|
| reading the action | 20 | 1.9 s | 2.5 s | 923 tokens | 38 |
| narrating | 25 | 4.4 s | 9.7 s | 1,957 tokens | 40 |
| an NPC's thought | 3 | 1.5 s | 1.7 s | 440 tokens | 43 |
| building a scene | 2 | 7.8 s | 8.4 s | 452 tokens | 41 |

## Narrations to read

Dashes in the model's text are shown as hyphens.

### `01-bare-noun` turn 0: `[The story begins.]`

Engine: 

> YOU ARE
> Vine, a Slime whose body is composed of translucent, shifting material. You are alone in this world, with no memories of your past or purpose.
> You find yourself in a damp cave with a low ceiling. A thin stream of water trickles along the stone and gathers in a shallow pool nearby. The walls are rough and uneven, marked by patches of moss. In one corner lies a flat stone, its surface smooth and polished by time.
> The only exit from this space is a narrow tunnel leading northward into darkness. The air feels cool and damp, and the distant sound of dripping echoes through the chamber.

Notes: 2 rewrite(s), possible inventions: “The air feels cool and damp, and the distant sound of dripping echoes through the chamber.” (chamber).

Audit problems in the drafts: third person: address the player as 'you', not 'Vine'.

### `02-missing-things` turn 0: `[The story begins.]`

Engine: 

> At dawn on Wild, you wake in a damp cave with a low ceiling. A thin stream of water runs along the stone, gathering in a shallow pool nearby. The air is cold and musty, and the stone walls are slick with moisture. A flat stone lies nearby, smooth as if worn by the passage of time. To the north, a narrow tunnel leads deeper into the wilderness.

Notes: 2 rewrite(s).

Audit problems in the drafts: third person: address the player as 'you', not 'Vine'.

### `05-city-arrival` turn 0: `[The story begins.]`

Engine: 

> YOU ARE
> A Slime. Amorphous, shapeshifting, deceptively simple but masking high potential.
> Your race is Slime, rank E, with an Existence Value of 3,000 (D). Your class is Main Character, with the unique skill Predator, which absorbs the power, skills and appearance of monsters you defeat. You begin the story at Wild.
> The world announces to you: "Vine, male Slime (level 1), HP 13/13 (unhurt), power EV 3,000 (D)."
> You perceive your surroundings through your amorphous body: a damp cave with a low ceiling. A thin trickle of water runs along the stone and gathers in a shallow pool. There is a flat stone here. The only exit is a narrow tunnel to the north. You are alone.

Notes: 1 rewrite(s), possible inventions: “Your class is Main Character, with the unique skill Predator, which absorbs the power, skills and appearance of monsters you defeat.” (monsters).

Audit problems in the drafts: third person: address the player as 'you', not 'Vine'.

### `01-bare-noun` turn 3: `look around` (clean)

Engine: [LOOK] The character takes in their surroundings.

> Around you, water drips steadily from above into the shallow pool. The damp cave walls show signs of moisture and time. In the corner, a flat stone lies partially submerged in the trickling stream. The narrow tunnel to the north appears dark and uninviting, its opening promising no immediate comfort or insight. The air feels cool and damp on your amorphous body as you sense the world around you.

### `02-missing-things` turn 4: `take the flat stone` (clean)

Engine: [TAKE] Vine picks up the flat stone. It is now in the inventory.

> The flat stone shifts slightly as you lift it from the damp ground, its weight surprising in how smooth and natural it feels against your palm. The shallow pool beside you ripples faintly, disturbed by a subtle vibration in the air. Water drips steadily down from the cave's low ceiling, each drop joining the trickling stream that feeds into the pool.
