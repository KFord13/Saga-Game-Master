"""The world moving on its own: what happened while you were away, new scenes, chance meetings."""

from .. import scene, tracker, world
from .combat import hostile_present, verdict


def absence_events(rng, state, meta, loc, arrive, R):
    """The world moves on without you. On arrival at a place you have been before, roll one chance per
    day you were away, using the world's event table. Returns the events that happened."""
    we = meta.get("world_events")
    pl = tracker.place(state, loc)
    if not we or pl["last_visit"] is None:
        return []
    days = max(0, (arrive - pl["last_visit"]) // 1440)
    events = []
    for day in range(days):
        if len(events) >= we.get("max_per_absence", 2):
            break
        if rng.random() < we.get("per_day_chance", 0.04):
            e = rng.choice(we["table"])
            ago = max(1, days - day)
            events.append(e)
            for scar in e.get("scars", []):
                if scar not in pl["scars"]:
                    pl["scars"].append(scar)
            if e.get("mood"):
                pl["mood"], pl["mood_since"] = e["mood"], arrive
            R.lines.append(f"[WORLD] While you were away: {loc} {e['text']} (about {ago} day{'s' if ago != 1 else ''} ago).")
            R.facts.append(f"While {state['player']['name']} was away, {loc} {e['text']}.")
            e = dict(e, ago=ago)
            events[-1] = e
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
