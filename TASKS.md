# Next phases for Claude Code (v0.5 finished Phases 1 to 4)

Same working rules as before: read CLAUDE.md first, one phase at a time, short plan first, tests for
everything, run the suite with -b, commit, report, then STOP and wait for "continue".

## Phase 5: coins and shops
- Make coins a number on the player (state["player"]["coins"]), not an item. Loot entries can give coins
  (world.json loot entry with "coins": [min, max]).
- A shop is a scene feature or NPC flagged by the scene generator only when the place card says there is
  trade (world.json `shop_hubs` keywords). New action kinds `buy` and `sell`, resolved by the engine with
  prices from a world.json `price_list`. Refuse when the item is not sold here or you cannot pay.
- Tests: buying, selling, refusing, coins from loot.

## Phase 6: evolutions
- world.json `evolutions`: per race, a list of {to, min_power, requires_item or requires_quest}. When the
  player qualifies, the engine offers it as a World Voice line; the player accepts with `evolve`.
  Race, power multiplier and a new skill change in the state, and the narrator only describes it.
- Tests: qualifying, refusing, the state change, the World Voice lines.

## Phase 7: NPC memory
- state["npcs"][name] = {"met": clock, "disposition": -3..3, "notes": [engine-written facts]}. Talking,
  helping, attacking and quests change disposition by fixed rules (no model). Present NPCs' memory goes to
  the narrator so people remember you.
- Tests: disposition changes, memory in the prompt, persistence across places.
