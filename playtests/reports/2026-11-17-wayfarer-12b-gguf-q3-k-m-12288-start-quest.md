# Playtest: Wayfarer-12B-GGUF:Q3_K_M at 12,288 context (2026-11-17)

SGM 0.14.0. Narrator `hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M`, director `hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M`, temperature 0.8, seed 1, card budget 30,758 characters. Ollama: 7.1 GB loaded, 97% on the GPU.

## Headline

| What | Result |
|---|---|
| Scenarios | 1 (3 turns: 3 narrated, 0 refused, 0 not understood, 0 errors) |
| Failed checks | 0 |
| Average narrated turn | 10.0 s (reading the action 2.2 s, narrating 8.4 s) |
| Slowest step | narrating: 8.4 s on average, 10.4 s at worst |
| Narrator prompt size | median 2,886 tokens, largest 2,961 of 12,288 (24%) |
| Prompts cut off by Ollama | 0 turns |
| Narrator speed | 34 tokens a second |
| Audit | 1 rewrites, 0 sentences deleted, 0 plain-text fallbacks |
| Caught in drafts | 1 invented people or places, 0 copied old sentences, 0 copied notes, 0 unrolled arrivals |
| Invented people or places left | 0 sentences in 0 of 3 narrations the player saw |

## Scenarios

| Scenario | Turns | Failed checks | Avg turn | Largest prompt | Rewrites | Deleted | Fallbacks | Inventions left |
|---|---|---|---|---|---|---|---|---|
| 13-start-quest | 3 | 0 | 10.0 s | 2,961 | 1 | 0 | 0 | 0 |

## Where the time goes

| Step | Calls | Average | Worst | Average prompt | Tokens a second |
|---|---|---|---|---|---|
| reading the action | 2 | 2.2 s | 2.2 s | 930 tokens | 37 |
| narrating | 4 | 6.3 s | 9.2 s | 2,751 tokens | 34 |

## Narrations to read

Dashes in the model's text are shown as hyphens.

### `13-start-quest` turn 1: `attack the starving direwolf`

Engine: [ATTACK] Vine attacks a starving direwolf (95% to hit): d20(15) +2 STR +2 PROF +5 TIER +2 WEAPON = 26 vs AC 12 -> HIT | damage 7 with tier scaling = 21 / [RESULT] a starving direwolf is DEFEATED. / [SOULS] +12 souls (12 gathered). / [XP] +40 XP.

> In a clearing near the edge of the Great Jura Forest, you stand amidst huts of branches and mud that comprise a small goblin village. The morning sun filters through the canopy above as smoke drifts lazily from a nearby cooking fire.
> A goblin village elder watches anxiously from his hut's entrance while fresh tracks in the soft earth suggest recent predator activity near the forest's edge. A clump of medicinal moss grows untouched nearby, its healing properties unknown to most.
> The starving direwolf prowls into view, its emaciated form and matted fur marking it as a desperate threat. It snarls, revealing yellowed fangs, before charging at you with frightening speed. You brace for impact as the creature lunges forward, its intent clear - this will be a fight for survival.

Notes: 1 rewrite(s).

Audit problems in the drafts: invented people or place: 'wolf' is not in the SCENE.

### `13-start-quest` turn 0: `[The story begins.]` (clean)

Engine: [SCENE] Rimuru notices you, a newcomer, and walks over to speak with you. / [SCENE] Direwolf tracks circle a small goblin village, and its elder begs any passer-by for help. / [QUEST] New quest: 'Wolves at the Village Edge' from a goblin village elder: Drive off the starving direwolf that prowls the village and bring back medicinal moss for the wounded.

> Deep in the dense foliage of the Great Jura Forest, a small clearing opens up at the edge of a goblin village. Makeshift huts constructed from branches and mud dot the area, their rustic appearance blending seamlessly with the forest's natural beauty.
> As the sun rises, its golden rays filter through the canopy above, casting long shadows across the village below. The morning air is crisp and cool, carrying with it the faint aroma of wood smoke from a cooking fire near one of the huts. Nearby, a clump of medicinal moss grows undisturbed, its healing properties known only to those who seek it out.
> A goblin village elder stands at the entrance to his home, his weathered green skin etched with worry lines as he gazes anxiously toward the forest's edge. His posture reflects his concern, as though sensing an unseen threat. In the distance, fresh tracks in the soft earth suggest that a large predator has been prowling nearby, their presence evident in the village elder's restless demeanor.
> To the west, a well-worn deer path leads deeper into the forest, its entrance beckoning both adventure and danger for any who dare to venture along it. The forest's ancient trees loom overhead, their massive trunks reaching toward the sky, their branches intertwining like fingers in prayer.

### `13-start-quest` turn 2: `take the medicinal moss` (clean)

Engine: [TAKE] Vine picks up the a clump of medicinal moss. It is now in the inventory. / [QUEST] 'Wolves at the Village Edge': objective done: Obtain a clump of medicinal moss / [QUEST COMPLETE] 'Wolves at the Village Edge' (reward: 50 XP) / [XP] +50 XP.

> A clump of medicinal moss now rests within your inventory, its soft texture a stark contrast to the rough, uneven ground on which it grew. The healing properties of the moss are now at your disposal, though you must find a way to properly utilize them for maximum effect.
> The village elder watches with a visible sigh of relief as you claim the medicinal moss, clearly pleased that the task he assigned has been completed. Nearby, smoke from the cooking fire drifts lazily through the air, carrying the aroma of simple yet hearty goblin cuisine.
