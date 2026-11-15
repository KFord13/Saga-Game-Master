# Next phases for Claude Code (v0.9 finished Phases 1 to 10)

Same working rules as before: read CLAUDE.md first, one phase at a time, short plan first, tests for
everything, run the suite with -b, commit, report, then STOP and wait for "continue".

Phases 5 (coins and shops), 6 (evolutions), 7 (NPC memory), 8 (companions), 9 (equipment) and
10 (escape and tactics) are done; see CHANGELOG.md.

## Phase 8: companions (done in 0.8.0)
- world.json `party`: {"max": 3, "min_disposition": 3}. `recruit` someone present who is loyal enough
  (Phase 7 disposition); refused with how they feel otherwise, or when the party is full. `dismiss` sends a
  companion away (they stay where you are).
- Companions travel with you (added to every new scene, marked as your companion), fight the target you
  attack, and can be the one a hostile hits (dice pick). A companion at 0 HP falls. Attacking a companion
  makes them leave and turn hostile. Resting heals them. Their memory of you goes wherever they go.

## Phase 9: equipment (done in 0.9.0)
- World.json item stats (`attack`, `defense`) on price list and loot entries. `equip` / `unequip` a weapon
  and armor you carry; the engine adds them to attack rolls, damage and AC. Bought swords finally matter.
- Tests: bonuses in the dice lines, unequipping, selling an equipped item, items without stats.

## Phase 10: escape and tactics (done in 0.9.0)
- Leaving a scene with a hostile present is a DEX check against the strongest hostile (failure: it gets a
  free attack and you stay). A `defend` action raises AC for one enemy turn.
- Tests: escaping, failing to escape, defending, advisor warnings about escape odds.
