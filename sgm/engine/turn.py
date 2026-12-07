"""One whole turn from the player's text to the saved result, and the opening of a new game."""

import random
import time
import zlib

import httpx

from .. import config, debuglog, llm, tracker, ui
from .base import OPENING, Result, player_said, speech
from .advisors import advisor_notices, advisor_speech
from .social import start_quest
from .world_sim import new_scene
from .actions import hint, intent_text, read_action, resolve
from .narration import LEFT_OUT, build_prompt, narrate, npc_thought


def run_turn(save, text, R, state, rec=None):
    """Print, narrate, and save one turn. Nothing is saved if narration fails."""
    meta = save.meta()
    ui.status_bar(state, meta)
    if R.lead:
        ui.out(R.lead + "\n\n")
    trace, removed, rejected = [], 0, False
    t0 = time.time()
    speech = advisor_speech(R.lines, meta)
    story = [l for l in R.lines if not l.startswith(("[INSIGHT]", "[THOUGHT]"))]   # those are written separately
    said = player_said(text) if story else ""          # your own words: written by the engine, exactly as typed
    if said:
        ui.out(said + "\n\n")
    try:
        if speech and not story:              # only the advisor spoke: nothing happened out there to narrate
            narration = ""
        elif config.AUDIT == "off":
            system, user, *_ = build_prompt(save, state, meta, text, story, R.pins)
            parts = []
            for piece in llm.stream_chat([{"role": "system", "content": system}, {"role": "user", "content": user}]):
                parts.append(piece)
                ui.out(piece)
            narration = "".join(parts).strip()
            ui.out("\n")
            trace.append({"draft": narration, "problems": []})
        else:
            ui.out("Narrating...")
            narration, removed, rejected = narrate(save, state, meta, text, story, trace, R.pins)
            ui.out("\x1b[2K\r" + narration + "\n")
            if removed:
                print(f"[audit] removed {removed} sentence(s) that invented names, objects or events.")
            if rejected:
                print("[audit] the narrator kept breaking the rules, so this is plain engine text. Try /retry.")
    except KeyboardInterrupt:
        print("\n[interrupted, turn not saved]")
        return False
    except httpx.HTTPError as e:
        print(f"\n[model error: {e}. Turn not saved]")
        return False
    narration = (said + "\n\n" + narration).strip() if said else narration
    try:
        thought = npc_thought(save, state, meta, text, story, R.pins, R.thinker) if R.thinker else ""
    except (httpx.HTTPError, KeyboardInterrupt):
        thought = ""                                   # a thought is flavor: never lose the turn over it
    for extra in (thought, speech):
        if extra:
            ui.out(("\n" if narration else "") + extra + "\n")
            narration = (narration + "\n\n" + extra).strip()
    ui.engine_block(R.lines)
    save.add_turn(text, "\n".join(R.lines), narration, state, R.events)
    if rec is not None:
        debuglog.record({**rec, "outcome": "narrated", "engine_lines": R.lines, "attempts": trace,
                         "narration": narration, "removed": removed, "plain_text": rejected, "left_out": list(LEFT_OUT),
                         "narrate_seconds": round(time.time() - t0, 2)})
    return True


def take_turn(save, text, rng=None):
    """One turn. `rng` is the dice: a seeded one makes the turn repeatable (the playtests pass one)."""
    state = tracker.ensure_state(save.state())
    meta = save.meta()
    state.setdefault("world_seed", zlib.crc32((save.get_kv("state0") or "").encode()))   # an older save: from its start
    if state["game_over"]:
        print("Your character has fallen. Use /undo to rewind.")
        return False
    rng = rng or random.Random()
    llm.take_calls()             # the debug record of this turn lists only this turn's model calls
    if state["scene"] is None:   # a save from an older version: build the scene now
        new_scene(save, state, meta, rng, state["location"])
    t0 = time.time()
    action = read_action(state, meta, text)
    ui.thought(intent_text(action))
    rec = {"player_text": text, "action": action, "parse_seconds": round(time.time() - t0, 2)}
    if action["kind"] == "unclear":
        lines = hint(state)
        ui.engine_block(lines)
        debuglog.record({**rec, "outcome": "unclear", "engine_lines": lines, "attempts": []})
        return True
    R = resolve(save, state, action, rng, meta)
    if R.refused:
        ui.engine_block(R.lines)
        debuglog.record({**rec, "outcome": "refused", "engine_lines": R.lines, "attempts": []})
        return True
    return run_turn(save, text, R, state, rec)


def greeter(save, state):
    """Who walks up to a newcomer at the start: the first person the start place's card names
    (a capital's card names its ruler first). None if the card names nobody alive."""
    index = save.index()
    place = index.find(state["location"])
    if not place or place["kind"] != "location":
        return None
    named = [(m.start(), c) for c in index.cards
             if c["kind"] == "character" and not c.get("deprecated") and c["name"] not in state["dead"]
             and c["id"] in index.rx for m in [index.rx[c["id"]].search(place["text"])] if m]
    return min(named, key=lambda x: x[0])[1] if named else None


def begin(save, rng=None, scene=None):
    """The opening turn. `rng` is the dice. `scene` is a ready-made starting scene: the playtests and the
    tests give one so every run starts from the same facts; the game lets the director build it."""
    state = tracker.ensure_state(save.state())
    meta = save.meta()
    llm.take_calls()
    tracker.place(state, state["location"])
    first = (meta.get("start_quests") or {}).get(state["location"]) if not state["quests"] else None
    quest = start_quest(state, meta, first) if first else None       # before the scene: its people are placed in it
    if scene is None:
        new_scene(save, state, meta, rng or random.Random(), state["location"])
    else:
        state["scene"] = scene
        for s in [s for s in state["seeds"] if s["location"].lower() == state["location"].lower()]:
            state["seeds"].remove(s)                  # a ready-made scene gets the quest's people and things too
            if s["kind"] == "npc":
                scene["npcs"].append({"name": s["name"], "desc": s.get("desc", ""), "hostile": s.get("hostile", True),
                                      "power": s.get("power"), "fresh": True})
            else:
                scene["items"].append({"name": s["name"].lower(), "desc": s.get("desc", ""), "hidden": False})
    tracker.add_fact(state, f"{state['player']['name']} begins the story at {state['location']}.")
    R = Result()
    intro, opening = save.get_kv("intro"), meta.get("opening")
    if not opening:
        R.lines = ["[SCENE] " + intro]
    else:                       # the world's own words (world.json "opening"), then who you are, then the narrator
        text = opening.get("awakening") or "{intro}"
        R.lead = text.replace("{intro}", intro) if "{intro}" in text else text + "\n\n" + intro
        who = opening.get("greeter") and not quest and greeter(save, state)     # a start job's giver is the local who greets
        if who:
            if not tracker.find(state["scene"]["npcs"], who["name"]):
                state["scene"]["npcs"].append({"name": who["name"], "desc": who["text"][:100], "hostile": False,
                                               "power": (who.get("stats") or {}).get("power"), "fresh": True})
            R.lines = [f"[SCENE] {who['name']} notices you, a newcomer, and walks over to speak with you."]
            tracker.add_fact(state, f"{who['name']} came over to greet {state['player']['name']}, a newcomer.")
    if quest:
        R.lines += [f"[SCENE] {first['situation']}" if first.get("situation") else "",
                    f"[QUEST] New quest: '{quest['title']}' from {quest['giver']}: {quest['summary']}"]
        R.lines = [l for l in R.lines if l]
        tracker.add_fact(state, f"{quest['giver']} asked {state['player']['name']} for help: {quest['title']}.")
        advisor_notices(save, state, meta, R)          # Raphael and the like: the first step, unasked
    return run_turn(save, OPENING, R, state, {"player_text": OPENING, "action": {"kind": "opening"}, "parse_seconds": 0})
