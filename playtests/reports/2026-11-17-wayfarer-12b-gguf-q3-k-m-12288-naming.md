# Playtest: Wayfarer-12B-GGUF:Q3_K_M at 12,288 context (2026-11-17)

SGM 0.13.0. Narrator `hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M`, director `hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M`, temperature 0.8, seed 1, card budget 30,758 characters. Ollama: 7.1 GB loaded, 97% on the GPU.

## Headline

| What | Result |
|---|---|
| Scenarios | 1 (4 turns: 4 narrated, 0 refused, 0 not understood, 0 errors) |
| Failed checks | 0 |
| Average narrated turn | 12.3 s (reading the action 1.8 s, narrating 10.0 s, an NPC's thought 1.0 s) |
| Slowest step | narrating: 10.0 s on average, 17.6 s at worst |
| Narrator prompt size | median 2,434 tokens, largest 2,817 of 12,288 (22%) |
| Prompts cut off by Ollama | 0 turns |
| Narrator speed | 42 tokens a second |
| Audit | 4 rewrites, 1 sentences deleted, 0 plain-text fallbacks |
| Caught in drafts | 0 invented people or places, 5 copied old sentences, 1 copied notes, 0 unrolled arrivals |
| Invented people or places left | 0 sentences in 0 of 4 narrations the player saw |

## Scenarios

| Scenario | Turns | Failed checks | Avg turn | Largest prompt | Rewrites | Deleted | Fallbacks | Inventions left |
|---|---|---|---|---|---|---|---|---|
| 12-nameless-naming | 4 | 0 | 12.3 s | 2,817 | 4 | 1 | 0 | 0 |

## Where the time goes

| Step | Calls | Average | Worst | Average prompt | Tokens a second |
|---|---|---|---|---|---|
| reading the action | 3 | 1.8 s | 1.8 s | 965 tokens | 42 |
| narrating | 8 | 5.0 s | 8.4 s | 2,480 tokens | 42 |
| an NPC's thought | 3 | 1.0 s | 1.3 s | 510 tokens | 46 |

## Narrations to read

Dashes in the model's text are shown as hyphens.

### `12-nameless-naming` turn 2: `help Rimuru carry the crates`

Engine: [HELP] Nameless Goblin helps Rimuru. / [THOUGHT] Rimuru trusts you.

> You are a level 1 male Goblin in Capital City Tempest. You stand in the wide plaza, surrounded by bustling townsfolk and the gentle splash of a nearby fountain. Wooden crates of supplies are stacked nearby, waiting to be carried to the storehouse. Rimuru, an imposing figure with striking silver-blue hair and deep golden eyes, approaches you. Their casual demeanor and friendly grin belie their immense power as they ask your name.
> (Rimuru thinks: I suppose I must be more careful around them - they seem to have some ability to sense approaching danger, despite their young age and lack of experience.)

Notes: 2 rewrite(s), 1 sentence(s) deleted.

Audit problems in the drafts: third person: address the player as 'you', not 'Nameless Goblin'; repeats an earlier narration word for word: describe this moment in new words; copied the game's notes: tell the story, never repeat headers, stats or rules.

### `12-nameless-naming` turn 3: `Rimuru, will you give me a name?`

Engine: [NAMING] Rimuru gives the Goblin with no name a name: Vyura. / [WORLD VOICE] Name acquired: Vyura. / [NAMING] Rimuru names Vyura, and the name binds Vyura to them as their subordinate. / [WORLD VOICE] Existence Value increased from 900 to 1,800.

> Standing in Capital City Tempest's busy plaza, you are a level 1 male Goblin who has just received a name from Rimuru. The stone fountain nearby continues its gentle splashing as townsfolk bustle about their day, carts rattling over the paving stones.
> Rimuru grins at you, their deep golden eyes still piercing even as they remain casual and friendly despite their overwhelming power. "Welcome to Tempest, Vyura! Hope you enjoy your time here." Their words seem to have triggered something in you, and before you can respond, a sudden drowsiness overwhelms your body. Rimuru watches with a knowing smile as you fall into a deep sleep, your evolution having begun.
> (Rimuru thinks: After watching Vyura's evolution, Rimuru muses: "I'm impressed.)

Notes: 2 rewrite(s).

Audit problems in the drafts: third person: address the player as 'you', not 'Vyura'; time skip: 'Hours later'.

### `12-nameless-naming` turn 0: `[The story begins.]` (clean)

Engine: [SCENE] Rimuru notices you, a newcomer, and walks over to speak with you.

> Welcome to the beginning of your adventure as an anonymous Goblin in the world of Rimuru.
> You find yourself standing in the center of a bustling plaza within Capital City Tempest, surrounded by the constant hum of activity and the gentle splash of a nearby fountain. The stone pavement beneath your feet is smooth and clean, contrasting sharply with the wooden crates stacked haphazardly near a large storehouse door. The air is filled with the mingled scents of fresh wood, spices, and the ever-present aroma of life in this vibrant city.
> The morning sun casts long shadows across the plaza as townsfolk go about their day, their voices blending into a backdrop of rattling carts and distant conversation. Your first experience here is marked by the arrival of Rimuru, an imposing figure with striking silver-blue hair and deep golden eyes that seem to pierce through you, despite their seemingly childlike demeanor.

### `12-nameless-naming` turn 1: `talk to Rimuru` (clean)

Engine: [TALK] Nameless Goblin speaks with Rimuru. / [THOUGHT] Rimuru is friendly toward you.

> A towering presence approaches you, the aura of a being far more powerful than any Goblin could ever hope to be. The person before you has striking silver-blue hair and deep golden eyes that seem to pierce through you, despite their seemingly childlike demeanor.
> "Yo!" Rimuru's face breaks into a wide grin as they speak. "Welcome to Tempest! I'm Rimuru, the big cheese around here. You're new, right? What's your name?" Their curiosity is evident, but their manner remains casual and friendly, despite the overwhelming power that surrounds them.
> (Rimuru thinks: This Goblin isn't as weak as he seems.)
