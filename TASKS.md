# What remains

The plan is FABLE_PROMPT.md (Phases 0 to 11). The owner's choices are in DECISIONS.md. The working rules
are in FABLE_PROMPT.md section 8: one phase at a time, a short plan first, tests for everything, run the
suite with -b, commit, report, then STOP and wait for "continue".

The old phase list (coins and shops up to escape and tactics) is finished; see CHANGELOG.md. The phase
numbers below are the new plan's numbers.

## Phases
- [x] Phase 0: baseline commit, health check, the owner's decisions (2026-11-15)
- [x] Phase 8, first part, pulled forward at the owner's request: the app follows the Omarchy theme (0.10.0)
- [x] Phase 1: real-model playtest harness (`sgm playtest`) and the baseline report (2026-11-15)
- [x] Phase 2: the engine is a package of ten files (2026-11-15). resolve() was split by action at the
      start of Phase 5 (0.15.0).
- [x] Phase 3: narrator honesty, round 2 (0.12.0, 2026-11-15): background life, invented people and places,
      copied sentences, copied notes, unrolled arrivals, the prompt guard. Left: see "Found in Phase 3".
- [x] Phase 4: models measured (0.13.0, 2026-11-17): Wayfarer-12B stays; see playtests/reports/2026-11-17-models.md.
      Left: the owner decides whether to keep the two downloaded models (12.2 GB).
- [ ] Phase 5: the living world. Done: resolve() split by action (0.15.0 part 1), the world map and real
      travel times (part 2), threats, factions and the seeded world clock (part 3). Next: what an attack
      leaves (prices, refugees, follow-up quests, named deaths by D2), then news ([RUMOR], /news, advisors)
      and the chronicle for the narrator and digest. The canon timeline is skipped (D16).
- [ ] Phase 6: skills that cost something, signature skills, effects and injuries
- [ ] Phase 7: AI Dungeon parity and world-building tools. Done in 0.11.0: Do/Say modes, Author's Note,
      Plot Essentials, /notes, /export. Left: the story card editor in the app (browse, search, edit,
      create; save to the pack with a backup, or to this save only; warn about everyday keywords).
- [ ] Phase 8: look and feel 2.0
- [ ] Phase 9: accuracy pass on the Tensura cards
- [ ] Phase 10 (optional, ask first): smarter card recall
- [ ] Phase 11 (only when the owner says go): Dragon Ball Super world pack

## Found in Phase 5
- Threats strike only places on the map. A part of a town (a guild hall in Tempest) gets nothing, and threats
  never strike while you are there: your own encounter dice cover the days you spend at a place.
- Tensura's old event table still has "was attacked by monsters", an attack with no cause, next to the real
  threats. The owner decides whether to keep it (DECISIONS.md).
- A place's mood is checked against the day you set out, so after a long trip it can show a few days longer
  than its week.
- Off the world map, travel still takes the old fixed 4 hours: Golden City El Dorado (another continent),
  The Frost Palace (the Ice Continent), The Star Palace (another world), Demon Capital (no known place),
  Wild and "You don't know..". The owner decides whether and how they join the map (DECISIONS.md).

## Found by the Phase 1 baseline (playtests/reports/2026-11-15-wayfarer-12b-gguf-q3-k-m-12288.md)
- Prompts are NOT being cut: the largest, on a turn built to match as many cards as possible, was 8,561 of
  12,288 tokens (69%). The median narrator prompt is about 2,200 tokens. Section 5 problem 2 is not real today.
- FIXED (0.10.0): the director wrote a whole story into the action's "summary" field (180 tokens on average,
  700 at the cap): most of the 5 s "reading the action" step, and 11 of 106 reads ran out of tokens and were
  retried (17 s each). Now 1.8 s, no failed reads.
- FIXED (0.10.0): bare nouns ("sword", "potion", "guild", "serpent") were read as take, use, check or talk.
  An engine rule now makes any fragment "not understood". Gold set: 87% -> 100% (62 of 64 on the original labels).
- FIXED (0.11.0): the narrator ignored the player's quoted words; the engine writes them now. Still open
  (Phase 3): people invent small facts while talking ("you asked about registering earlier", "there is a
  small orientation fee"), and the narrator sometimes writes a thought line itself ("He thinks: ...").
- FIXED (0.12.0): header leaks ("SCENE NOTES:", the status line) are an audit rule now.
- FIXED (0.12.0): invented crowds and townsfolk. Busy places have engine-written background life, and
  people or places the scene lacks are an audit rule (the rough count was 28 sentences in 17 of 37 narrations).
- Speed: 12,288 context runs 97% on the GPU at 41 tokens a second; 8,192 runs 100% on the GPU at 49. On the
  same scenarios a narrated turn took 7.4 s against 6.1 s (17% faster at 8,192). DECIDED: 12,288 stays (D8).
- Gold set: 56 of 64 inputs read right (87%).

## Found in Phase 3 (playtests/reports/*p3*.md, tests/labeled_narration.json)
- The audit rules were tuned on the same 408 labeled sentences they are tested on. Check them on new real
  narrations whenever the word lists change.
- Not caught: invented NAMED places built from known words ("Tempest Market Street"), invented small facts in
  speech ("you are here for orientation?", "goblins were spotted a week ago"), invented looks ("wings forming
  behind Rimuru's back", "tall, muscular build"), invented objects outside the short object list ("a wooden
  sign", "old furniture"). Speech facts and looks need card accuracy first (Phase 9).
- World events do not change background life yet: after "was attacked by monsters" the vendors still call out
  their prices (the mood line says "fearful"). Phase 5: let an event carry its own `ambient`.
- Scenes are still rebuilt from scratch on every arrival (Phase 5).
- FIXED (0.15.0): resolve() was one 430-line function (actions.py); now one handler per action.

## The RPG update (0.14.0, asked by the owner on 2026-11-17): done
Raphael answers what is asked and suggests, /hint, the nameless start and naming, a starting quest for every
starting place, Baldur's Gate 3 style abilities, skills, slots, weight and rarity, the character sheet, ASCII
art and effects. Left: the plain terminal (sgm --plain) shows the sheet's portrait but no place or event art;
saving throws are on the sheet but nothing rolls them yet (Phase 6 effects will).

## Found in the RPG update (0.14.0)
- The narrator sometimes describes the moment before the result instead of the result: a direwolf killed in
  one hit was narrated as charging, "this will be a fight for survival" (scenario 13, real model).

## Found in Phase 4
- The audit misses invented places built from allowed words: "the blacksmith's shop" passes because a shop
  word (the market stall) is in the scene. And a name inside quotes that is not speech (a nameplate reading
  "Yannis") is not checked.
- NPC thoughts invent things ("In truth, he's far more skilled than any normal traveler", "this guy moves like
  a demon"). They are audited for names and objects only.
- With the copied-sentence rule, Wayfarer-12B needs about one rewrite a turn (36 copies caught in 25 turns).
  Turn time is still at the Phase 1 baseline, but this is where narrating time goes.

## Found in Phase 0, not fixed (outside that phase)
- `uv run python -m sgm` does not read `~/.config/sgm/env` (only the `sgm` command loads it). FIXED in part
  (0.13.0): the fallback is now Wayfarer-12B, not qwen3:8b; other settings in the file still need `sgm`.
- Two different models (narrator and director) cannot stay loaded together on 8 GB: each swap took 3.6 to
  5.5 s, twice per turn. A data point for Phase 4's director options.
- The `sgm` command stores this folder's full path, so moving or renaming the folder breaks it until
  `scripts/install.sh` is run again (it pointed at `sgm-v05`, which was gone). README now says so.
- The app-launcher entry was regenerated and passes `desktop-file-validate`, but nobody has clicked it yet
  (Phase 8).
- FABLE_PROMPT.md differs from this machine in small ways: 0.9 added 16,550 lines (not about 18,900), and
  the suite takes 35 s here (not 50).
