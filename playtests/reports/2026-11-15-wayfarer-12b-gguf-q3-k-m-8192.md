# Playtest: Wayfarer-12B-GGUF:Q3_K_M at 8,192 context (2026-11-15)

SGM 0.10.0. Narrator `hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M`, director `hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M`, temperature 0.8, seed 1, card budget 16,422 characters. Ollama: 6.6 GB loaded, 100% on the GPU.

## Headline

| What | Result |
|---|---|
| Scenarios | 4 (17 turns: 12 narrated, 2 refused, 3 not understood, 0 errors) |
| Failed checks | 1 |
| Average narrated turn | 6.1 s (reading the action 3.4 s, narrating 3.4 s, an NPC's thought 1.2 s) |
| Slowest step | narrating: 3.4 s on average, 7.5 s at worst |
| Narrator prompt size | median 1,660 tokens, largest 2,822 of 8,192 (34%) |
| Prompts cut off by Ollama | 0 turns |
| Narrator speed | 49 tokens a second |
| Audit | 2 rewrites, 0 sentences deleted, 0 plain-text fallbacks |
| Possible inventions | 9 sentences in 4 of 12 narrations (a rough count, not yet verified) |

## Scenarios

| Scenario | Turns | Failed checks | Avg turn | Largest prompt | Rewrites | Deleted | Fallbacks | Possible inventions |
|---|---|---|---|---|---|---|---|---|
| 01-bare-noun | 4 | 0 | 3.4 s | 1,607 | 0 | 0 | 0 | 0 |
| 02-missing-things | 5 | 0 | 4.5 s | 1,431 | 0 | 0 | 0 | 0 |
| 06-fight-and-loot | 5 | 0 | 6.1 s | 1,766 | 0 | 0 | 0 | 4 |
| 10-quoted-speech | 3 | 1 | 7.7 s | 2,822 | 2 | 0 | 0 | 5 |

## Failed checks

- `10-quoted-speech` turn 1, `say "Where is the guild?" to the clerk` (narrated): narration_has: wanted ['Where is the guild?'], got "Blumund capital, Day 1, 08:10. You stand near a small square in Blumund's capital. A market stall stands under a striped awning, and the guild hall's notice board hangs by its door. Near the well, a g"

## Where the time goes

| Step | Calls | Average | Worst | Average prompt | Tokens a second |
|---|---|---|---|---|---|
| reading the action | 13 | 3.4 s | 5.5 s | 925 tokens | 49 |
| narrating | 14 | 2.9 s | 4.5 s | 1,825 tokens | 49 |
| an NPC's thought | 3 | 1.2 s | 1.3 s | 271 tokens | 52 |

## Narrations to read

Dashes in the model's text are shown as hyphens.

### `10-quoted-speech` turn 0: `[The story begins.]`

Engine: 

> You wake up inside a small room with peeling wallpaper and a thin blanket. Outside your window, you can see the city of Blumund. The sun is just beginning to rise, casting long shadows across the cobblestone streets. A note on your nightstand reads: "Your first day as an adventurer begins now. Report to the Free Guild to start your training."
> The Free Guild building stands tall and imposing in the center of town, its weathered stone facade adorned with banners bearing the guild's insignia. Nearby, a small market square bustles with early morning activity, vendors setting up their stalls as the first customers arrive. The air is crisp and clear, promising a beautiful autumn day.

Notes: 1 rewrite(s), possible inventions: “You wake up inside a small room with peeling wallpaper and a thin blanket.” (room); “Outside your window, you can see the city of Blumund.” (city); “The sun is just beginning to rise, casting long shadows across the cobblestone streets.” (streets); “The Free Guild building stands tall and imposing in the center of town, its weathered stone facade adorned with banners bearing the guild's insignia.” (building); “Nearby, a small market square bustles with early morning activity, vendors setting up their stalls as the first customers arrive.” (customers).

Audit problems in the drafts: third person: address the player as 'you', not 'Vine'.

### `06-fight-and-loot` turn 2: `attack the gray wolf`

Engine: [ATTACK] Vine attacks a gray wolf (95% to hit): d20(17) +2 STR +2 PROF +5 TIER +2 WEAPON = 28 vs AC 12 -> HIT | damage 5 with tier scaling = 15 / [RESULT] a gray wolf HP 2/17. / [COUNTER] a gray wolf attacks Vine (35% to hit): d20(6) +0 STR +2 PROF -5 TIER = 3 vs AC 11 -> MISS / [RESULT] Vine HP 14/14.

> The clearing falls still as the wolf collapses to the ground, its lifeblood pooling into the grass. You remain alert, though the beast lies motionless, its final breath spent. The fang it left behind glints dully in the dim light, a trophy of your triumph over this wild creature.
> (A gray wolf thinks: In that moment of combat, the wolf felt an unexpected dread as they faced Vine's skill.)

Notes: possible inventions: “You remain alert, though the beast lies motionless, its final breath spent.” (beast); “The fang it left behind glints dully in the dim light, a trophy of your triumph over this wild creature.” (creature).

### `06-fight-and-loot` turn 3: `attack the gray wolf`

Engine: [ATTACK] Vine attacks a gray wolf (95% to hit): d20(10) +2 STR +2 PROF +5 TIER +2 WEAPON = 21 vs AC 12 -> HIT | damage 12 with tier scaling = 36 / [RESULT] a gray wolf is DEFEATED. / [SOULS] +15 souls (33 gathered). / [XP] +40 XP.

> Standing in a small clearing surrounded by towering old trees, you survey your surroundings. The ground beneath your feet is soft and yielding, marked by flattened grass and gnawed bones that suggest recent hunting activity. A narrow path leading east winds its way between the trees, offering an exit from this wild expanse.
> As you observe your surroundings, a gray wolf emerges from the undergrowth, its movements fluid and purposeful as it approaches with clear intent. The wolf's sharp teeth glint in the dim light filtering through the canopy, and its muscular form suggests it is no stranger to violence.

Notes: possible inventions: “The wolf's sharp teeth glint in the dim light filtering through the canopy, and its muscular form suggests it is no stranger to violence.” (stranger).

### `01-bare-noun` turn 0: `[The story begins.]` (clean)

Engine: 

> Your thoughts are disjointed, fragmented like your consciousness. You don't remember being born, having a past or even who you are.
> You are aware of being aware, and that's it.
> A damp cave with a low ceiling surrounds you. A thin trickle of water runs along the stone and gathers in a shallow pool. You notice the smooth flat stone near the pool. There is a narrow tunnel to the north. The air feels cool, and the place smells faintly of damp earth and minerals.

### `01-bare-noun` turn 3: `look around` (clean)

Engine: [LOOK] The character takes in their surroundings.

> Wild.
> You drift in the damp cave with its low ceiling, the air thick with the faint scents of minerals and water. The shallow pool glimmers faintly as a trickle of water flows along the stone, creating a soothing ambient sound that mingles with the occasional distant drip echoing through the cavern. Near the pool, a smooth flat stone rests silently, its surface reflecting the dim light.
> The narrow tunnel to the north stretches into darkness, promising further exploration. As you take in your surroundings, awareness of yourself slowly crystallizes: you are here, in this moment, though the memories of how you came to be remain elusive.
