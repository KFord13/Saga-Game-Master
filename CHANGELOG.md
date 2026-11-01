# Changelog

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
