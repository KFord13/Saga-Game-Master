# Changelog

## 0.8.0
Game (Phase 8: companions)
- People who are loyal to you (disposition +3, world.json `party`) join when you `recruit` them
  ("come with me, Gobta"). Anyone less trusting says no and the engine tells you how they feel.
  Up to 3 companions; `dismiss` sends one away (they stay where you are).
- Companions travel with you, fight whatever you attack ([ALLY] rolls), and the dice can pick them
  instead of you when a hostile strikes. A companion at 0 HP falls. Attack a companion and they leave
  and turn on you. Resting heals them. Their memory of you goes wherever they go.
- The status bar shows your allies; autocomplete offers recruit and dismiss; /stats lists the party.

App
- The story types with rhythm: a beat after each sentence and comma. The advisor's words type fast
  and mechanical, its thinking and people's thoughts slowly.
- Big moments get a shimmering banner: level up, rank up, evolution, new quest, quest complete,
  victory, falling, a new companion, and the name of each new place before it is described.
- The HP bar drains or fills over a second and the number flashes red or green when HP changes.

Thought processes
- How the game read what you typed is shown first (✧ attack → a lone wild beast · STR · medium),
  so you can see why something was refused.
- The person you talked to, helped, attacked or recruited gets a private thought, in violet:
  (Gobta thinks: ...). The engine picks who thinks and tells the model how they feel about you, who
  they are (their card) and who you are; one short separate model call words it (the narrator would
  not keep the format). Thoughts that invent names, speak of themselves in the third person or say
  nothing are dropped. Costs a few seconds on those turns only.
- Advisor skills show their thinking before an answer (⟐ Raphael: Thought Acceleration ▸ Analytical
  Appraisal ▸ Parallel Calculation), from world.json `advisor_skills` "process".
- The narrator can no longer write 《 》 advisor words itself, or copy them from earlier turns.

## 0.7.0
Game
- Advisor skills (world.json `advisor_skills`; in Tensura: Raphael, Ciel, Manas). If you have one, it
  works as your inner AI:
  - Ask it anything ("Raphael, what is that beast?", "talk to Raphael", "analyze this place").
    It answers from what the engine knows: the EP of anyone here and whether you can win, how people
    feel about you, items and prices, what a story card says about a name, your next quest steps,
    what an evolution still needs. It finds hidden things without a roll. It never guesses: an
    unknown name gets "no information".
  - It speaks up by itself once per scene: hostile threats, something concealed, a quest target
    that is here, low HP.
  - Asking takes no time, no enemy gets a free attack, and there is no narrator call, so it is
    instant. Its words are written by the engine in the world's voice ("Answer.", "Notice."),
    inside 《 》, so they are always exactly right.
- Skills: using a skill you have adds +5 to the roll and the narrator gets that skill's card.
  Claiming a named skill you do not have ("I use Predator") is refused. Your own skills' cards
  reach the narrator every turn, not only the first few.
- Dialogue: spoken words go in quotes, your own quoted words are kept as you wrote them, and people
  speak the way their story cards describe them. Talking to "the vendor" at a market stall talks
  to whoever works it, and the engine tells the narrator exactly what they sell.
- Story cards: a canon character who is not here may be talked about, but a sentence where they act
  ("Rimuru walks in") is rewritten or removed.
- People you meet for the first time no longer say they remember you.

App
- Dialogue is colored apart from the narration, and the advisor's 《 》 words in their own color.
- Settings panel (F2 or /settings): narrator model, director model, context and temperature,
  changed while the game runs. Apply, or apply and save as default (~/.config/sgm/env, the old file
  kept as env.bak). Switching frees the old model's GPU memory and loads the new one right away.
  In the plain terminal: /settings model N | director N|same | ctx N | temp X | save.

## 0.6.0
Game
- Coins: a number on your character (status bar, /stats, /inventory), not an item. The Merchant's
  coin pouch is 50 coins. Loot entries with "coins": [min, max] go straight into your purse.
- Shops: towns, markets and other trading places (world.json `shop_hubs`, matched against the
  place name and its card) get a trader when the scene is built. `buy` and `sell` use the world's
  `price_list`; traders pay half the listed price and only buy what is on the list. Bought items
  keep their effect (a healing potion heals when you use it). No trader, not for sale, or not
  enough coins: refused, no time passes. Autocomplete offers what is for sale and what you can sell.
- Evolutions (world.json `evolutions`, per race): each entry has `to`, `min_power`, and optionally
  `requires_item` (an exact item you carry, used up), `requires_quest` (a number of completed
  quests), `power_mult` and `skill`. The World Voice tells you once when you qualify; type
  `evolve` to accept. Race, power, rank and skills change in the engine; the narrator only describes
  it. Without the conditions, `evolve` is refused and tells you what each evolution needs.
- People remember you. Talking (up to friendly), helping (new `help` action), attacking and
  finishing someone's job change how they feel about you (-3 to +3) by fixed engine rules, with
  short engine-written notes. Everyone present, and what they remember, goes to the narrator.
  Named characters are the same person everywhere; a generic "guard" is remembered only where you
  met them. `/people` lists everyone you have met.
- The narrator now sees your skills.

Old saves: `sgm refresh N` gives a save the new world rules (shops, prices, evolutions).

## 0.5.0
Game
- Loot: defeated generic creatures drop items from the world's loot table (dice decide). Drops lie
  on the ground until you take them. Named canon characters never drop loot.
- EP growth: every level-up multiplies your Existence Value (world.json `progression`), and the
  World Voice announces the increase and any new rank.
- The world moves on: places remember when you left. Coming back after days, the engine rolls the
  world's event table once per day you were away (world.json `world_events`). Scars, mood and
  people who left show up in the scene and the narration.
- Memory: 20 recent facts in full plus a condensed day-by-day digest of everything older, all
  engine-written. Context raised to 12,288 tokens (scripts/ollama-tune.sh keeps it on the GPU).
- The narrator says "you". Third-person drafts are rewritten, never deleted.
- Debug log (SGM_DEBUG=1) and /debug: every draft, every audit problem, every timing.
- Model calls stop the moment a JSON answer is complete (no more 3-minute runaway generations),
  have token and time caps, and report live progress.
- Fixed: places that share a name with a faction (Beast Kingdom Eurazania) can be traveled to.

App
- Autocomplete: `/` lists commands; while typing an action it suggests what is possible right
  now (items you can see, people present, exits, things you carry). Tab completes, arrows choose.
- Live loading line: what the model is doing, elapsed time, a token progress bar and tokens/s.
  "Reading the story so far" means the model is still taking in the context.
- Dice roll on screen, then the story types itself out (Esc shows it all at once).
- Boot screen, gradient logo, HP bar, turn dividers, quest counter, no scrollbar,
  footer with the model, context size and the speed of the last call.

Tools
- `sgm migrate OLD_DIR` brings your card fixes, wiki downloads and settings to a new version.
- Installer uses Omarchy's way of opening terminal apps when available.
