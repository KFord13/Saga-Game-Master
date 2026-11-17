# Playtest: Wayfarer-12B-GGUF:Q3_K_M at 12,288 context (2026-11-16)

SGM 0.12.0. Narrator `hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M`, director `hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M`, temperature 0.8, seed 1, card budget 30,758 characters. Ollama: 7.1 GB loaded, 97% on the GPU.

## Headline

| What | Result |
|---|---|
| Scenarios | 5 (21 turns: 18 narrated, 2 refused, 1 not understood, 0 errors) |
| Failed checks | 0 |
| Average narrated turn | 12.4 s (reading the action 2.0 s, narrating 8.7 s, an NPC's thought 1.0 s, building a scene 6.8 s, writing a quest 2.4 s) |
| Slowest step | narrating: 8.7 s on average, 16.6 s at worst |
| Narrator prompt size | median 2,394 tokens, largest 3,733 of 12,288 (30%) |
| Prompts cut off by Ollama | 0 turns |
| Narrator speed | 40 tokens a second |
| Audit | 17 rewrites, 11 sentences deleted, 0 plain-text fallbacks |
| Caught in drafts | 14 invented people or places, 18 copied old sentences, 10 copied notes, 0 unrolled arrivals |
| Invented people or places left | 0 sentences in 0 of 18 narrations the player saw |

## Scenarios

| Scenario | Turns | Failed checks | Avg turn | Largest prompt | Rewrites | Deleted | Fallbacks | Inventions left |
|---|---|---|---|---|---|---|---|---|
| 02-missing-things | 5 | 0 | 3.5 s | 1,398 | 1 | 0 | 0 | 0 |
| 05-city-arrival | 4 | 0 | 14.6 s | 3,733 | 5 | 7 | 0 | 0 |
| 07-quest | 4 | 0 | 12.7 s | 3,135 | 4 | 2 | 0 | 0 |
| 08-leave-and-return | 4 | 0 | 14.4 s | 2,877 | 3 | 0 | 0 | 0 |
| 10-quoted-speech | 4 | 0 | 11.1 s | 2,580 | 4 | 2 | 0 | 0 |

## Where the time goes

| Step | Calls | Average | Worst | Average prompt | Tokens a second |
|---|---|---|---|---|---|
| reading the action | 16 | 2.0 s | 2.4 s | 1,027 tokens | 39 |
| narrating | 35 | 4.5 s | 7.1 s | 2,381 tokens | 40 |
| an NPC's thought | 3 | 1.0 s | 1.4 s | 231 tokens | 44 |
| building a scene | 5 | 6.8 s | 8.5 s | 487 tokens | 43 |
| writing a quest | 1 | 2.4 s | 2.4 s | 303 tokens | 43 |

## Narrations to read

Dashes in the model's text are shown as hyphens.

### `05-city-arrival` turn 1: `go to Capital City Tempest`

Engine: [TRAVEL] Vine goes to Capital City Tempest (4h 00m).

> - World Voice announcements are formal and mechanical in tone. - Never write words for the player's advisor skill (such as Raphael). The game shows its words to the player itself.

Notes: 2 rewrite(s), 6 sentence(s) deleted.

Audit problems in the drafts: time skip: 'the next day'; copied the game's notes: tell the story, never repeat headers, stats or rules; invented name: Changes.

### `10-quoted-speech` turn 0: `[The story begins.]`

Engine: 

> A small square in Blumund's capital. A market stall stands under a striped awning, and the guild hall's notice board hangs by its door. You are standing on a cobblestone path in the heart of Blumund's bustling capital. Market stalls line both sides of the square, their colorful awnings casting patches of shade as vendors hawk their wares to early morning shoppers. The guild hall looms imposing nearby, its weathered stone walls bearing witness to centuries of adventurers seeking fortune and fame. A wooden notice board creaks gently in the breeze, adorned with parchments detailing various quests and requests for skilled adventurers. The clink of coins being counted at the market stalls mingles with the soft murmur of conversation as people go about their day. A stone well stands nearby, its water cool and fresh, drawing both thirsty passersby and those seeking to wash away the dust of the road. In the distance, the north road stretches toward the Great Jura Forest, its path marked by the occasional traveler heading out on some grand adventure or returning home after months away.

Notes: 2 rewrite(s), 2 sentence(s) deleted.

Audit problems in the drafts: invented people or place: 'bakery' is not in the SCENE; third person: address the player as 'you', not 'Vine'; copied the game's notes: tell the story, never repeat headers, stats or rules.

### `05-city-arrival` turn 3: `walk into the north district`

Engine: [TRAVEL] Vine goes to Administrative District (0h 30m).

> Do not add anything extra: You are alone on a bustling street lined with well-maintained government buildings. The marble fountain's gentle spray provides a peaceful counterpoint to the busy administrative activity around you. You see no people or creatures nearby, and no quests appear available.

Notes: 2 rewrite(s), 1 sentence(s) deleted.

Audit problems in the drafts: invented people or place: 'workers' is not in the SCENE; invented people or place: 'merchants' is not in the SCENE; repeats an earlier narration word for word: describe this moment in new words; invented people or place: 'plaza' is not in the SCENE; invented people or place: 'traveler' is not in the SCENE; copied the game's notes: tell the story, never repeat headers, stats or rules.

### `02-missing-things` turn 4: `take the flat stone` (clean)

Engine: [TAKE] Vine picks up the flat stone. It is now in the inventory.

> A cool damp air fills the cave, accompanied by the soft gurgle of water trickling along the stone walls. The narrow tunnel to the north remains a dark passage leading deeper into the wild, its entrance framed by jagged rocks.
> The flat stone in your hand feels smooth and heavy, its surface unmarred by time or weather. A faint sheen catches the dim light, revealing subtle variations in color across its surface - a natural beauty hidden in this seemingly ordinary rock.

### `05-city-arrival` turn 2: `look around` (clean)

Engine: [LOOK] The character takes in their surroundings.

> Standing in Rimuru City's bustling marketplace, you observe the lively atmosphere. Merchants hawk their wares at nearby stalls while townsfolk weave between them. The air is thick with the aroma of food and the sounds of haggling. A weary traveler leans against a wall, watching the scene unfold. You notice the fountain in the central plaza spouting water into the air, its steady rhythm creating a soothing backdrop to the marketplace's bustle.
