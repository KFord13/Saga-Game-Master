"""Fights: who the foe is, gear and armor, each exchange of blows, loot, running away, the party."""

import math

from .. import dice, tracker, world
from .base import DEFEND_AC, SLOTS


# ---------------------------------------------------------------- foes
def get_foe(save, state, npc, meta):
    """Combat stats for a creature that is present in the scene."""
    p = state["player"]
    power = npc.get("power")
    card = save.index().find(npc["name"])
    if not power and card and card.get("stats"):
        s = card["stats"]
        if card["kind"] == "character" and s.get("power"):
            power = s["power"]
        elif card["kind"] == "race" and s.get("ev_range"):
            power = int(math.sqrt(s["ev_range"][0] * s["ev_range"][1]))
    if not power:
        power = max(100, int(p["power"] * 0.6))
    tier = world.tier_of(meta, power) if meta.get("power", {}).get("mode") == "log" else p["tier"]
    foe = {"name": npc["name"], "level": tier + 1, "tier": tier, "power": power,
           "max_hp": 14 + 3 * tier, "ac": 12 + tier // 4,
           "stats": {k: 10 + tier // 2 for k in dice.STATS}}
    foe["hp"] = state["foes"].get(foe["name"], foe["max_hp"])
    return foe


def drop_loot(save, rng, meta, foe_name, sc, R, p):
    """Dice and the world's loot table decide what a defeated creature leaves on the ground.
    Named canon characters never drop loot. Drops lie in the scene until the player takes them;
    entries with "coins": [min, max] go straight into the player's purse."""
    table = meta.get("loot")
    if not table:
        return []
    card = save.index().find(foe_name)
    if card and card["kind"] == "character":
        return []
    drops = [e for e in table if rng.random() < e.get("chance", 0)]
    coins = sum(rng.randint(*e["coins"]) for e in drops if "coins" in e)
    items = [e for e in drops if "coins" not in e]
    for d in items:
        sc["items"].append({"name": d["name"].lower(), "desc": d.get("desc", ""), "hidden": False})
    if items:
        names = ", ".join(d["name"] for d in items)
        R.lines.append(f"[LOOT] {foe_name} leaves behind: {names}.")
        R.facts.append(f"{foe_name} left behind {names} at {sc['location']}.")
    if coins:
        p["coins"] += coins
        R.lines.append(f"[LOOT] {p['name']} takes {coins} coins from {foe_name} (purse: {p['coins']} coins).")
        R.facts.append(f"{p['name']} took {coins} coins from {foe_name}.")
    if not drops:
        R.lines.append(f"[LOOT] {foe_name} leaves nothing of value.")
    return drops


def hostile_present(state):
    return [n for n in state["scene"]["npcs"] if n["hostile"]]


def condition(p):
    """How hurt the player is, in words the narrator can show."""
    f = p["hp"] / p["max_hp"] if p["max_hp"] else 0
    return ("unhurt" if f >= 1 else "lightly hurt" if f > 0.7 else "wounded" if f > 0.4
            else "badly wounded" if f > 0.15 else "barely standing")


def verdict(gap):
    """A power-tier gap (theirs minus yours) in plain words."""
    return ("far stronger than you; fighting it is not advised" if gap >= 2 else "stronger than you" if gap == 1
            else "about as strong as you" if gap == 0 else "weaker than you" if gap == -1 else "no threat to you")


def escape_difficulty(p, foe):
    """Getting away from a fight is an Acrobatics (Dexterity) check; the stronger the foe, the harder.
    Capped below impossible, so a natural 20 always gets you out."""
    gap = foe["tier"] - p["tier"]
    return "trivial" if gap <= -2 else "easy" if gap == -1 else "medium" if gap == 0 else "hard" if gap == 1 else "very_hard"


def escape_odds(p, foe):
    dc = dice.DC_TABLE[escape_difficulty(p, foe)]
    return dice.chance(dc - dice.mod(p["stats"]["dex"]) - dice.proficiency(p["level"]))


# ---------------------------------------------------------------- equipment
def gear(p, meta, slot):
    """The equipped weapon or armor while you still carry it, as (name, bonus), else None.
    Selling or dropping it unequips it by itself."""
    name = (p.get("equipped") or {}).get(slot)
    if name and tracker.find_exact(p["inventory"], name):
        bonus = world.item_stats(meta, name).get(SLOTS[slot], 0)
        if bonus:
            return name, bonus
    return None


def fighter(p, meta, defending=False):
    """The player as the dice see them: weapon bonus to hit and damage; every other worn piece (armor, shield,
    helmet, boots, a ring...) and a raised guard on AC."""
    w = gear(p, meta, "weapon")
    worn = sum(g[1] for s in SLOTS if s != "weapon" for g in [gear(p, meta, s)] if g)
    return dict(p, weapon=w[1] if w else 0, ac=p["ac"] + worn + (DEFEND_AC if defending else 0))


def equip(p, meta, name, R, auto=False):
    """Ready a weapon or put on a piece of gear, in its own slot. auto: only into an empty slot (a newly bought or
    found item)."""
    st = world.item_stats(meta, name)
    slot = st.get("slot")
    if not slot or (auto and gear(p, meta, slot)):
        return None
    p.setdefault("equipped", {})[slot] = name
    what = f"+{st['attack']} to attack rolls and damage" if slot == "weapon" else f"+{st['defense']} AC"
    R.lines.append(f"[EQUIP] {p['name']} {'readies' if slot == 'weapon' else 'puts on'} the {name} ({what}).")
    return slot


# ---------------------------------------------------------------- companions
def party_here(state):
    """Companions in the scene (they always are, unless they just fell)."""
    return [n for n in state["scene"]["npcs"] if n.get("companion")]


def leave_party(state, name):
    """Someone stops traveling with you. Their memory of you stays with them, where they are now."""
    c = next(c for c in state["party"] if c["name"] == name)
    state["party"].remove(c)
    for n in state["scene"]["npcs"]:
        if n["name"] == name:
            n.pop("companion", None)
    here = tracker.npc_key(name, state["location"])
    if c["key"] != here and c["key"] in state["npcs"]:
        state["npcs"][here] = state["npcs"].pop(c["key"])


def strike(save, state, meta, rng, foe, R, tag, defending=False):
    """A hostile attacks you or one of your companions; the dice pick who. A companion at 0 HP falls."""
    p, allies = state["player"], party_here(state)
    ally = rng.choice(allies + [None]) if allies else None
    if ally is None:
        c = dice.attack(rng, foe, fighter(p, meta, defending))
        R.lines.append(f"[{tag}] " + c["line"])
        if c["hit"]:
            p["hp"] -= c["damage"]
        return c
    af = get_foe(save, state, ally, meta)
    c = dice.attack(rng, foe, af)
    R.lines.append(f"[{tag}] " + c["line"])
    if c["hit"]:
        af["hp"] -= c["damage"]
        state["foes"][af["name"]] = max(0, af["hp"])
        if af["hp"] <= 0:
            leave_party(state, ally["name"])
            state["scene"]["npcs"].remove(ally)
            state["dead"].append(ally["name"])
            R.lines.append(f"[RESULT] {ally['name']} falls.")
            R.facts.append(f"{ally['name']}, {p['name']}'s companion, fell at {state['location']}.")
            R.events.append((state["clock"], state["location"], f"{ally['name']} fell defending {p['name']}."))
        else:
            R.lines.append(f"[RESULT] {ally['name']} HP {af['hp']}/{af['max_hp']}.")
    return c
