# What remains

The plan is FABLE_PROMPT.md (Phases 0 to 11). The owner's choices are in DECISIONS.md. The working rules
are in FABLE_PROMPT.md section 8: one phase at a time, a short plan first, tests for everything, run the
suite with -b, commit, report, then STOP and wait for "continue".

The old phase list (coins and shops up to escape and tactics) is finished; see CHANGELOG.md. The phase
numbers below are the new plan's numbers.

## Phases
- [x] Phase 0: baseline commit, health check, the owner's decisions (2026-11-15)
- [ ] Phase 1: real-model playtest harness (`sgm playtest`)
- [ ] Phase 2: split the engine into modules (no behavior change)
- [ ] Phase 3: narrator honesty, round 2, and the context budget
- [ ] Phase 4: measure models on this laptop (up to 2 downloads approved)
- [ ] Phase 5: the living world
- [ ] Phase 6: skills that cost something, signature skills, effects and injuries
- [ ] Phase 7: AI Dungeon parity and world-building tools
- [ ] Phase 8: look and feel 2.0
- [ ] Phase 9: accuracy pass on the Tensura cards
- [ ] Phase 10 (optional, ask first): smarter card recall
- [ ] Phase 11 (only when the owner says go): Dragon Ball Super world pack

## Found in Phase 0, not fixed (outside that phase)
- `uv run python -m sgm` does not read `~/.config/sgm/env` (only the `sgm` command loads it). Without it,
  `config.MODEL` falls back to `qwen3:8b`, not Wayfarer. Phase 1: the harness must name its model and
  context itself. Phase 4: fix the fallback when the model is chosen.
- Wayfarer at 12,288 context is 97% GPU and 3% CPU (7.1 GB loaded, 6.7 of 8.0 GB VRAM). At 8,000 it is
  100% GPU (6.6 GB). Phase 1 should measure tokens per second at both sizes before 12,288 stays the default.
- Two different models (narrator and director) cannot stay loaded together on 8 GB: each swap took 3.6 to
  5.5 s, twice per turn. A data point for Phase 4's director options.
- The `sgm` command stores this folder's full path, so moving or renaming the folder breaks it until
  `scripts/install.sh` is run again (it pointed at `sgm-v05`, which was gone). README now says so.
- The app-launcher entry was regenerated and passes `desktop-file-validate`, but nobody has clicked it yet
  (Phase 8).
- FABLE_PROMPT.md differs from this machine in small ways: 0.9 added 16,550 lines (not about 18,900), and
  the suite takes 35 s here (not 50).
