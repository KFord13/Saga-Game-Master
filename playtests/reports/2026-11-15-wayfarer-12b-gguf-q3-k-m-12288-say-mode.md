# Playtest: Wayfarer-12B-GGUF:Q3_K_M at 12,288 context (2026-11-15)

SGM 0.10.0. Narrator `hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M`, director `hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M`, temperature 0.8, seed 1, card budget 30,758 characters. Ollama: 7.1 GB loaded, 97% on the GPU.

## Headline

| What | Result |
|---|---|
| Scenarios | 1 (4 turns: 4 narrated, 0 refused, 0 not understood, 0 errors) |
| Failed checks | 0 |
| Average narrated turn | 7.4 s (reading the action 1.7 s, narrating 5.4 s, an NPC's thought 0.8 s) |
| Slowest step | narrating: 5.4 s on average, 6.9 s at worst |
| Narrator prompt size | median 2,466 tokens, largest 2,567 of 12,288 (20%) |
| Prompts cut off by Ollama | 0 turns |
| Narrator speed | 40 tokens a second |
| Audit | 1 rewrites, 0 sentences deleted, 0 plain-text fallbacks |
| Possible inventions | 1 sentences in 1 of 4 narrations (a rough count, not yet verified) |

## Scenarios

| Scenario | Turns | Failed checks | Avg turn | Largest prompt | Rewrites | Deleted | Fallbacks | Possible inventions |
|---|---|---|---|---|---|---|---|---|
| 10-quoted-speech | 4 | 0 | 7.4 s | 2,567 | 1 | 0 | 0 | 1 |

## Where the time goes

| Step | Calls | Average | Worst | Average prompt | Tokens a second |
|---|---|---|---|---|---|
| reading the action | 3 | 1.7 s | 1.7 s | 1,026 tokens | 41 |
| narrating | 5 | 4.3 s | 6.1 s | 2,337 tokens | 40 |
| an NPC's thought | 3 | 0.8 s | 0.8 s | 231 tokens | 46 |

## Narrations to read

Dashes in the model's text are shown as hyphens.

### `10-quoted-speech` turn 0: `[The story begins.]`

Engine: 

> Kingdom of Blumund. A small square in Blumund's capital. You stand near a market stall under a striped awning, where various goods are displayed for sale. A guild hall notice board hangs by its door, and a stone well stands nearby.
> The fruit vendor's table is set up not far from the market stall, with an array of fresh produce arranged in neat rows. The guild clerk inside the hall has their head down, appearing to be engaged in paperwork at their desk. A wooden crate sits empty near the market stall, its contents having been sold or moved elsewhere.
> The north road leads out of town, stretching toward the Great Jura Forest, while the tavern door to your left offers shelter and warmth. The air is crisp and cool, typical of the early morning hours in Blumund's capital.

Notes: possible inventions: “The north road leads out of town, stretching toward the Great Jura Forest, while the tavern door to your left offers shelter and warmth.” (town).

### `10-quoted-speech` turn 2: `"Thank you," I tell the clerk.`

Engine: [TALK] Vine speaks with a guild clerk. / [THOUGHT] a guild clerk is friendly toward you.

> You say, "Thank you."
> Within the guild hall, the clerk glances at his paperwork before looking back up to you with a smile. "You're quite welcome! I'm glad to be of assistance." He leans forward slightly, his tone becoming more subdued. "I should mention though - if you're interested in joining our guild here, there's a small orientation fee. It's quite reasonable, of course, but I thought it best to let you know up front."
> The clerk gestures towards the notice board behind him, where various job listings and information about guild membership are posted. "We have plenty of opportunities available for those looking to start their adventuring career. If you're interested, I'd be happy to walk you through the application process."
> (A guild clerk thinks: In truth, he's far more skilled than any normal traveler should be...)

Notes: 1 rewrite(s).

Audit problems in the drafts: invented name: Representative.

### `10-quoted-speech` turn 1: `say "Where is the guild?" to the clerk` (clean)

Engine: [TALK] Vine speaks with a guild clerk. / [THOUGHT] a guild clerk is friendly toward you.

> You say, "Where is the guild?"
> From within the guild hall, the clerk lifts his head and smiles warmly. "The Blumund branch of the Freedom Association? You'll find it right here, sir. Welcome to our humble abode." He gestures at the notice board by the door.
> "I'm just finishing up some paperwork, but please feel free to browse our current quest listings. If you need any assistance, don't hesitate to ask."
> (A guild clerk thinks: In truth, he's far more skilled than any normal traveler should be...)

### `10-quoted-speech` turn 3: `say "Is the north road safe?"` (clean)

Engine: [TALK] Vine speaks with a guild clerk. / [THOUGHT] a guild clerk is friendly toward you.

> You say, "Is the north road safe?"
> As the guild clerk finishes organizing some papers, he glances up at you with a warm smile that falters slightly as he processes your question. "Safe? Well, that's a bit of a loaded term, isn't it?" He pauses, his brow furrowing slightly.
> "The north road leads to the Great Jura Forest, and while it's the main route between here and the Federation, I wouldn't call it safe in the strictest sense." His tone becomes more subdued, and he leans forward slightly. "The forest is still quite dangerous, you see. Monsters, bandits, you name it. But for those brave enough to venture out, we have plenty of opportunities for lucrative quests."
> He straightens up, his smile returning. "Of course, for the less adventurous sorts, we also have a few escort missions available. But I warn you, those are often quite competitive." He gestures at the notice board behind him, where several jobs are listed. "Speaking of which, we've just posted a new quest that might be of interest. It's a bit... unique, shall we say?"
> (A guild clerk thinks: In truth, he's far more skilled than any normal traveler should be...)
