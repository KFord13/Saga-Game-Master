"""The world moving on its own: what happened while you were away, new scenes, chance meetings."""

import random

from .. import scene, tracker, world
from .combat import hostile_present, verdict


def defense(meta, place):
    """A map place's defense, in power: its own (world.json `geography`), else its ruling faction's, else 0."""
    own = (meta.get("geography") or {}).get("places", {}).get(place, {})
    ruler = next((f for f in (meta.get("factions") or {}).values() if place in f.get("places", [])), {})
    return own.get("defense", ruler.get("defense", 0))


def targets(meta, threat):
    """The map places a threat can strike: its own list, else every place in its home region."""
    places = (meta.get("geography") or {}).get("places", {})
    return threat.get("targets") or [p for p, v in places.items() if v.get("region") == threat.get("home")]


def attack(r, meta, threat, place):
    """A threat strikes a place: d20 plus 5 for every power tier the threat has over the place's defense (as in
    any fight). Under 11 it is repelled, under 20 the place is damaged, else overrun. The event comes from
    world.json `attack_outcomes`, with a death count rolled in its range."""
    # shortcut: worlds without a log power scale have no tiers, so it is a plain d20; give them a rule when one has threats
    total = r.randint(1, 20) + 5 * (world.tier_of(meta, threat["power"]) - world.tier_of(meta, defense(meta, place)))
    outcome = "repelled" if total < 11 else "damaged" if total < 20 else "overrun"
    o = meta["attack_outcomes"][outcome]
    dead = r.randint(*o.get("dead", (0, 0)))
    return dict(o, text=o["text"].format(threat=threat["name"]) + (f", about {dead} dead" if dead else ", nobody died"),
                dead=dead, outcome=outcome)


def absence_events(state, meta, loc, arrive, R):
    """The world moves on without you. Every whole day you were away from loc has its own dice, seeded by (save
    seed, place, day): working a day out late gives the same result as on time, and /retry cannot change it.
    A day you spend any part of at a place has no world event there (your own dice cover it). The world's
    event table rolls only where you have been before; threats (world.json `threats`) strike the map places
    they can reach, from day 0. Everything lands in the save's dated chronicle. Returns the events."""
    we, pl, here = meta.get("world_events"), tracker.place(state, loc), world.map_name(meta, loc)
    threats = [t for t in meta.get("threats", []) if here in targets(meta, t)]
    first = pl["last_visit"] is None
    if first and not threats:
        return []
    seed, end = state.get("world_seed", 0), arrive // 1440
    events = []
    for day in range(0 if first else pl["last_visit"] // 1440 + 1, end):
        r = random.Random(f"{seed}:{loc}:{day}")
        if we and not first and sum("outcome" not in e for e in events) < we.get("max_per_absence", 2) \
                and r.random() < we.get("per_day_chance", 0.04):
            events.append(dict(r.choice(we["table"]), day=day))
        for t in threats:                     # each threat has its own dice, so one never shifts another's
            r = random.Random(f"{seed}:{loc}:{day}:{t['name']}")
            if r.random() < t["per_day"]:
                events.append(dict(attack(r, meta, t, here), day=day))
    when, who = ("Before you came", "came") if first else ("While you were away", "was away")
    for e in events:
        e["ago"] = ago = end - e["day"]
        for scar in e.get("scars", []):
            if scar not in pl["scars"]:
                pl["scars"].append(scar)
        if e.get("mood"):
            pl["mood"], pl["mood_since"], pl["ambient"] = e["mood"], e["day"] * 1440, e.get("ambient")
        R.lines.append(f"[WORLD] {when}: {loc} {e['text']} (about {ago} day{'s' if ago != 1 else ''} ago).")
        R.facts.append(f"{when.split()[0]} {state['player']['name']} {who}, {loc} {e['text']}.")
        state.setdefault("chronicle", []).append({"day": e["day"], "place": loc, "text": f"{loc} {e['text']}",
                                                  "dead": e.get("dead", 0)})
    return events


def new_scene(save, state, meta, rng, location, events=()):
    seeds = [s for s in state["seeds"] if s["location"].lower() == location.lower()]
    state["seeds"] = [s for s in state["seeds"] if s not in seeds]
    sc = scene.build(save, state, meta, rng, location, seeds)
    pl = tracker.place(state, location)
    for scar in pl["scars"]:                         # damage from earlier events stays visible
        if scar not in sc["features"]:
            sc["features"].append(scar)
    if pl.get("mood") and state["clock"] - pl.get("mood_since", state["clock"]) <= 7 * 1440:
        sc["mood"] = pl["mood"]
        if pl.get("ambient") is not None:            # after an attack, other life fills the streets
            sc["ambient"] = pl["ambient"]
    if events:
        sc["changes"] = [f"{e['text']} (about {e['ago']} day{'s' if e['ago'] != 1 else ''} ago)" for e in events]
        for e in events:                             # some people left because of what happened
            chance = e.get("npc_leave_chance", 0)
            sc["npcs"] = [n for n in sc["npcs"] if n["hostile"] or rng.random() >= chance]
    party = {c["name"] for c in state.get("party", [])}
    state["foes"] = {k: v for k, v in state["foes"].items() if tracker.is_named(k) or k in party}   # new place, new beasts
    sc["npcs"] = [n for n in sc["npcs"] if n["name"] not in party] + [   # your companions come with you
        {"name": c["name"], "desc": c["desc"], "hostile": False, "power": c["power"], "companion": True}
        for c in state.get("party", [])]
    here = {n["name"] for n in sc["npcs"]}
    sc["npcs"] += [{"name": s["name"], "desc": s.get("desc", ""), "hostile": False, "power": s["power"],
                    "subordinate": True}                # the subordinates you left here are still here
                   for s in state.get("subordinates", []) if s["home"].lower() == location.lower()
                   and s["name"] not in here and s["name"] not in state["dead"]]
    for n in sc["npcs"]:
        n["fresh"] = True          # no free attack on the turn you arrive
    state["scene"] = sc
    return sc


def maybe_encounter(rng, state, meta, minutes, R):
    """Dice decide whether something shows up while time passes. The narrator never decides this."""
    enc = meta.get("encounters")
    if not enc or minutes < 20 or hostile_present(state):
        return
    chance = min(enc.get("cap", 0.4), 1 - (1 - enc.get("per_hour", 0.05)) ** (minutes / 60))
    if rng.random() >= chance:
        return
    e = rng.choice(enc["table"])
    p = state["player"]
    power = max(100, int(p["power"] * e.get("power_mult", 1.0)))
    state["scene"]["npcs"].append({"name": e["name"], "desc": e.get("desc", ""), "hostile": e["hostile"],
                                   "power": power, "fresh": True})
    tier = world.tier_of(meta, power) if meta.get("power", {}).get("mode") == "log" else p["tier"]
    R.lines.append(f"[ENCOUNTER] {e['name']} arrives" + (" and is hostile." if e["hostile"] else ".")
                   + (f" It looks {verdict(tier - p['tier']).split(';')[0]}." if e["hostile"] else ""))
    R.facts.append(f"{e['name']} arrived at {state['location']}" + (" (hostile)." if e["hostile"] else "."))


def map_place(meta, state, loc):
    """Where loc is on the world map: itself, or the place a part of it lies in (a guild hall in Tempest is in
    Tempest; recorded when you walk in through an exit). None when nothing is known."""
    return world.map_name(meta, loc) or state["places"].get(loc, {}).get("within")
