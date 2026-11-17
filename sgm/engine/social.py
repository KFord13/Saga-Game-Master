"""People: naming someone (and what it costs), and the small jobs people hand out."""

import re

from .. import llm, scene, tracker, world
from .prompts import NAME_PROMPT, NAME_SCHEMA, QUEST_PROMPT, QUEST_SCHEMA
from .progression import award_xp, next_race, sync_subordinate
from .combat import get_foe


# ---------------------------------------------------------------- naming (world.json `naming`)
NAME_RE = re.compile(r"^[A-Z][a-z'-]{1,15}(?: [A-Z][a-z'-]{1,15})?$")


def given_name(raw):
    """The name the player gives, tidied ("gobzo" -> "Gobzo"), or None if it is not a usable name."""
    raw = str(raw or "").strip().strip("\"'.!?")
    n = " ".join(w[:1].upper() + w[1:] for w in raw.split())
    return n if raw.lower() != "none" and NAME_RE.match(n) else None


def drain(state, meta, cost, R):
    """Naming spends the namer's magicules: their power drops until they rest. Spending too much at once
    (`sleep_ratio` of their power) sends them into low magicule sleep: days pass and they wake recovered."""
    cfg, p, pw = meta["naming"], state["player"], meta.get("power", {})
    if cost <= 0:
        return
    if cost > p["power"] * cfg.get("sleep_ratio", 0.2):
        days = int(cfg.get("sleep_minutes", 4320)) // 1440
        state["clock"] += int(cfg.get("sleep_minutes", 4320))
        R.lines.append(f"[WORLD VOICE] Warning: magicules depleted ({cost:,}). Entering low magicule sleep.")
        R.lines.append(f"[REST] {p['name']} sleeps for {days} days and wakes fully recovered.")
        R.facts.append(f"{p['name']} fell into low magicule sleep for {days} days after naming.")
        return
    before = p["power"]
    p["power"], p["drained"] = before - cost, p.get("drained", 0) + cost
    if pw.get("mode") == "log":
        p["tier"] = world.tier_of(meta, p["power"])
    R.lines.append(f"[WORLD VOICE] {pw.get('unit_name') or 'Power'} spent on naming: {before:,} -> {p['power']:,}. "
                   "It returns with rest.")


def name_npc(save, state, meta, npc, new, R):
    """The player names someone. Someone with at most 1/`master_ratio` of your power becomes your subordinate:
    it costs you `cost_ratio` of their power (until you rest), and they gain power and evolve if their race has
    a step that needs a name. Someone stronger can only share a name as an equal: little cost, little gain,
    and only if they trust you. Returns a refusal, or None."""
    cfg, p, loc = meta["naming"], state["player"], state["location"]
    old = npc["name"]
    mem = state["npcs"].get(tracker.memory_key(state, old, loc))
    disp = mem["disposition"] if mem else 0
    their = get_foe(save, state, npc, meta)["power"]
    master = p["power"] >= their * cfg.get("master_ratio", 2)
    if disp < (0 if master else cfg.get("min_disposition", 2)):
        if master:
            return f"{old} {tracker.FEELINGS[disp]} and will not accept a name from you."
        return f"{old} is too strong to become your subordinate, and does not trust you enough to share a name."
    card = save.index().find(old, kind="race")
    race = card["name"] if card else None
    step = next_race(meta, race, named=True) if master else None
    mult = (step or {}).get("power_mult") or cfg.get("power_mult" if master else "equal_mult", 1)
    mult = sum(mult) / 2 if isinstance(mult, list) else float(mult)
    cost = int(their * (cfg.get("cost_ratio", 0.5) if master else cfg.get("equal_cost_ratio", 0.05)))
    m = state["npcs"].pop(tracker.memory_key(state, old, loc), None)     # they are someone now: one memory, everywhere
    for c in state["party"]:
        if c["name"] == old:
            c["name"], c["key"] = new, new
    if m:
        state["npcs"][new] = m
    state["foes"].pop(old, None)
    npc["name"], npc["power"] = new, int(their * mult)
    tracker.remember(state, new, loc, 3 if master else 1, "you gave them their name")
    R.lines.append(f"[NAMING] {p['name']} names {old} \"{new}\".")
    if step:
        R.lines.append(f"[WORLD VOICE] {new} evolves: {race} -> {step['to']}.")
    if master:
        s = {"name": new, "race": step["to"] if step else race, "power": npc["power"], "home": loc}
        state["subordinates"].append(s)
        npc["subordinate"] = True
        party = meta.get("party") or {}
        if not npc.get("companion") and party and len(state["party"]) < party.get("max", 3):
            npc["companion"] = True
            state["party"].append({"name": new, "desc": "", "power": npc["power"], "joined": state["clock"], "key": new})
            R.lines.append(f"[PARTY] {new} becomes {p['name']}'s subordinate and follows them.")
        elif not npc.get("companion"):
            R.lines.append(f"[NAMING] {new} becomes {p['name']}'s subordinate and waits at {loc}.")
        sync_subordinate(state, s)
        R.facts.append(f"{p['name']} named {old} '{new}' at {loc}; {new} is now {p['name']}'s subordinate.")
    else:
        npc["desc"] = f"{race or old}, who shares a name with {p['name']} as an equal"
        R.lines.append(f"[NAMING] Named as equals: {new} and {p['name']} are bound as friends, neither above the other.")
        R.facts.append(f"{p['name']} and {old} shared a name as equals; they are now called {new}.")
    drain(state, meta, cost, R)
    return None


GIVEN_NAME = re.compile(r"[A-Z][a-z]{1,11}(?:[ -][A-Z][a-z]{1,11})?")


def give_name(save, state, meta, namer, rng):
    """The name a namer gives the nameless player. The model suggests it in the namer's voice; the engine
    only takes a real new name (one or two capitalized words, not taken by anyone in this world or this
    save, not an ordinary word). Otherwise it falls back to world.json `naming.names`. None if nothing fits."""
    index, p = save.index(), state["player"]
    taken = ({c["name"].lower() for c in index.cards} | {w.lower() for c in index.cards for w in c["name"].split()}
             | {n["name"].lower() for n in state["scene"]["npcs"]} | {s["name"].lower() for s in state.get("subordinates", [])}
             | {d.lower() for d in state["dead"]} | set(tracker.tokens(namer["name"])))
    plain_words = {"hope", "brave", "light", "shadow", "storm", "star", "slime", "goblin", "wolf", "demon", "lord", "king"}
    fits = lambda n: (bool(GIVEN_NAME.fullmatch(n)) and n.lower() not in taken
                      and not any(w.lower() in plain_words or w.lower() in taken for w in re.split(r"[ -]", n)))
    card = index.find(namer["name"])
    msgs = [{"role": "system", "content": NAME_PROMPT.format(
                namer=namer["name"], world=meta["title"], kind=p["race"] + (f" ({p['gender']})" if p.get("gender") else ""),
                card=scene.trim_sentence(card["text"], 400) if card and card["kind"] == "character" else namer.get("desc", ""))},
            {"role": "user", "content": "The name:"}]
    for _ in range(2):
        raw = llm.json_chat(msgs, NAME_SCHEMA, temperature=0.9) or {}
        name = str(raw.get("name") or "").strip().strip('"\'.!')
        name = name[:1].upper() + name[1:]
        if fits(name):
            return name
    spare = [n for n in (meta.get("naming") or {}).get("names", []) if fits(n)]
    return rng.choice(spare) if spare else None


# ---------------------------------------------------------------- quests
def make_quest(save, state, meta, rng):
    index = save.index()
    here = state["location"].lower()
    places = [c for c in index.cards if c["kind"] == "location" and c["chargen"] and c["name"].lower() != here
              and not c["name"].rstrip().endswith("..") and c["name"].lower() != "wild"]
    if not places:
        return None
    dest = rng.choice(places)
    msgs = [{"role": "system", "content": QUEST_PROMPT.format(
                place=state["location"], dest=dest["name"], desc=dest["text"][:500], world=meta["title"])},
            {"role": "user", "content": "Write the job."}]
    raw = llm.json_chat(msgs, QUEST_SCHEMA, temperature=0.5)
    if not raw or not raw.get("goal_target"):
        return None
    clean = lambda s: s if not scene.PROPER.search(s.replace("A ", "").replace("An ", "")) or index.find(s) else s.lower()
    goal_type, target = raw["goal_type"], clean(raw["goal_target"].strip())
    verb = {"kill": "Defeat", "obtain": "Obtain", "talk": "Speak with"}[goal_type]
    reward = max(10, min(int(raw.get("reward_xp") or 20), 50 * state["player"]["level"]))
    q = tracker.new_quest(
        state, raw["title"][:60], clean(raw["giver"].strip())[:40], raw["summary"][:240],
        [{"text": f"Travel to {dest['name']}", "type": "reach", "target": dest["name"]},
         {"text": f"{verb} {target}", "type": goal_type, "target": target}], reward, dest["name"])
    if goal_type == "obtain":
        state["seeds"].append({"location": dest["name"], "kind": "item", "name": target, "quest": q["id"]})
    else:
        power = max(100, int(state["player"]["power"] * 0.8))
        state["seeds"].append({"location": dest["name"], "kind": "npc", "name": target, "hostile": goal_type == "kill",
                               "power": power, "quest": q["id"]})
    return q


def start_quest(state, meta, sq):
    """The starting place's own first job (world.json `start_quests`, keyed by place): fixed data, so every new game
    there begins with a clear, easy direction. The engine places its giver and its targets in the opening scene;
    hostile targets are weak (power_ratio of the player's power)."""
    here, p = state["location"], state["player"]
    verbs = {"kill": "Defeat", "obtain": "Obtain", "talk": "Speak with", "reach": "Travel to"}
    q = tracker.new_quest(state, sq["title"], sq["giver"], sq["summary"],
                          [{"text": f"{verbs[o['type']]} {o['target']}", "type": o["type"], "target": o["target"]}
                           for o in sq["objectives"]], int(sq.get("reward_xp") or 30), here)
    q.update({"giver_at": here, **{k: sq[k] for k in ("reward_coins", "reward_items") if sq.get(k)}})
    state["seeds"].append({"location": here, "kind": "npc", "name": sq["giver"], "desc": sq.get("giver_desc", ""),
                           "hostile": False, "power": sq.get("giver_power"), "quest": q["id"]})
    for o in sq["objectives"]:
        if o["type"] == "obtain":
            state["seeds"].append({"location": here, "kind": "item", "name": re.sub(r"^(?:a|an|the) ", "", o["target"]),
                                   "desc": o.get("desc", ""), "quest": q["id"]})      # "the sack", never "the a sack"
        elif o["type"] in ("kill", "talk"):
            state["seeds"].append({"location": here, "kind": "npc", "name": o["target"], "desc": o.get("desc", ""),
                                   "hostile": o["type"] == "kill", "quest": q["id"],
                                   "power": max(50, int(p["power"] * float(o.get("power_ratio", 0.4)))) if o["type"] == "kill" else None})
    tracker.remember(state, sq["giver"], here, 0, f"gave you the job '{q['title']}'")
    return q


def finish_quests(state, progress_lines, completed, R, meta=None):
    R.lines += progress_lines
    p = state["player"]
    for q in completed:
        award_xp(state["player"], q["reward_xp"], R.lines, meta)
        if q.get("reward_coins"):
            p["coins"] = p.get("coins", 0) + int(q["reward_coins"])
            R.lines.append(f"[REWARD] +{int(q['reward_coins'])} coins.")
        for it in q.get("reward_items", []):          # a shop item keeps its description and effect
            ware = tracker.find_exact(scene.wares(meta or {}), it["name"]) or {}
            tracker.add_item(p["inventory"], it["name"], 1, it.get("desc") or ware.get("desc", ""), it.get("effect") or ware.get("effect"))
            R.lines.append(f"[REWARD] {it['name']}.")
        R.facts.append(f"Quest completed: {q['title']}.")
        tracker.remember(state, q["giver"], q.get("giver_at", ""), 2, f"you finished their job '{q['title']}'")
