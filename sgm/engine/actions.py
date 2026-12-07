"""Reading the player's text as one action, and deciding what really happens (resolve)."""

import re
from types import SimpleNamespace

from .. import config, dice, llm, scene, tracker, ui, wiki, world
from .base import DEFEND_AC, Result, SELL_RATE, SKILL_KINDS, SLOTS, TIME_COST, looks_like_name
from .prompts import ACTION_SCHEMA, KINDS, PARSER_PROMPT, STANDALONE
from .progression import (award_xp, evolve, grow_power, needs_text, offer_evolution, open_evolutions, qualifies, reap)
from .combat import (drop_loot, equip, escape_difficulty, fighter, gear, get_foe, hostile_present, leave_party,
                     party_here, strike)
from .social import finish_quests, give_name, given_name, make_quest, name_npc
from .advisors import TOPICS, advisor, advisor_notices, analyze, asks_advisor
from .world_sim import absence_events, map_place, maybe_encounter, new_scene


# ---------------------------------------------------------------- reading the player's text
def parse_action(state, text):
    p = state["player"]
    sheet = (f"{p['name']}, {p['race']}, level {p['level']}, power tier {p['tier']}, "
             f"skills: {', '.join(p['techniques']) or 'none'}")
    msgs = [{"role": "system", "content": PARSER_PROMPT.format(
                sheet=sheet, scene=scene.scene_text(state["scene"]).replace("Loose items:", "ITEMS:").replace(
                    "People and creatures present:", "PRESENT:"),
                inventory=", ".join(i["name"] for i in p["inventory"]) or "nothing")},
            {"role": "user", "content": text}]
    a = llm.json_chat(msgs, ACTION_SCHEMA) or {"kind": "unclear"}
    for k, d in (("target", "none"), ("item", "none"), ("destination", ""), ("summary", text), ("skill", "none"), ("new_name", "none")):
        a[k] = a.get(k) or d
    if a.get("kind") not in KINDS:
        a["kind"] = "unclear"
    if a.get("difficulty") not in dice.DC_TABLE:
        a["difficulty"] = "medium"
    if a.get("stat") not in dice.STATS:
        a["stat"] = "str"
    a["raw"] = text
    return a


def intent_text(action):
    """How the game read what you typed (the director model's answer, before the engine decides)."""
    k = action["kind"]
    if k == "unclear":
        return "I could not read that as one action."
    obj = next((action[f] for f in ("target", "item", "destination") if (action.get(f) or "none").lower() != "none"), "")
    out = k + (f" → {obj}" if obj else "")
    if (action.get("skill") or "none").lower() != "none" and k != "insight":
        out += f" · using {action['skill']}"
    if k == "check" or (k != "attack" and action.get("difficulty") in ("very_hard", "impossible")):
        out += f" · {dice.STAT_NAMES[action['stat']]} · {action['difficulty'].replace('_', ' ')}"   # attacks roll vs armor
    return out


def hint(state):
    sc = state["scene"]
    out = ["[ENGINE] I could not turn that into one action, so nothing happened and no time passed.",
           "Try a full action: look around, search, take <item>, talk to <person>, attack <creature>, go <exit>, use <item>."]
    vis = scene.visible_items(sc)
    if vis:
        out.append("Items you can see: " + ", ".join(i["name"] for i in vis))
    if sc["npcs"]:
        out.append("Present: " + ", ".join(n["name"] for n in sc["npcs"]))
    if sc["exits"]:
        out.append("Exits: " + ", ".join(e["label"] for e in sc["exits"]))
    if hostile_present(state):
        out.append("In a fight you can: attack <foe>, defend, use a potion, or run (go <exit>, an Acrobatics roll).")
    shop = scene.shop_here(sc)
    if shop:
        out.append(f"For sale ({shop['name']}): " + ", ".join(f"{w['name']} {w['price']}" for w in shop["wares"]))
    out.append("Your inventory: " + (", ".join(i["name"] for i in state["player"]["inventory"]) or "nothing"))
    return out


# ---------------------------------------------------------------- resolving an action
def resolve(save, state, action, rng, meta):
    """Apply the action to the state using dice. Returns a Result. Nothing the state does not
    support is allowed to happen: unsupported actions are refused, no time passes, no narration is written."""
    R = Result()
    p, sc = state["player"], state["scene"]
    for m in state["npcs"].values():
        m.pop("new", None)                  # whoever you met last turn is not meeting you for the first time now
    kind = action["kind"]
    minutes = TIME_COST.get(kind, 10)
    name = p["name"]

    def refuse(msg):
        if msg.startswith("There is no '"):     # background life is scenery: there is no one in particular to act on
            asked = set(tracker.tokens(target_q))
            crowd = next((a for a in sc.get("ambient", []) if asked and asked <= set(tracker.tokens(a))), None)
            if crowd:
                msg = (f"The {crowd.split()[0]} are only the background of this place: no one among them stands out. "
                       + ("Someone in particular is here: " + ", ".join(n["name"] for n in sc["npcs"]) + "."
                          if sc["npcs"] else "Nobody in particular is here."))
        R.lines, R.refused = ["[ENGINE] " + msg], True
        return R

    item_q = action["item"] if action["item"].lower() != "none" else action["target"]
    target_q = action["target"] if action["target"].lower() != "none" else action["item"]
    skill_q = action.get("skill") or "none"
    adv = advisor(state, meta)
    used = None                                                # a skill the player really has and is using
    if kind in SKILL_KINDS and skill_q.lower() != "none":
        used = next((t for t in p["techniques"] if tracker.name_match(skill_q, t)), None)
        card = save.index().find(skill_q, kind="skill")
        if not used and card and tracker.name_match(skill_q, card["name"]):   # a named skill, not a magic category
            return refuse(f"You do not have the skill '{card['name']}'.")
        if used:
            c = save.index().find(used, kind="skill")
            if c:
                R.pins.append(c["id"])
            if kind != "insight":
                R.lines.append(f"[SKILL] {name} uses {used}.")
    bonus = dice.SKILL_BONUS if used and kind != "insight" else 0

    # thinker: the person the action was aimed at (they get a private thought); defending: a raised guard
    t = SimpleNamespace(save=save, state=state, action=action, rng=rng, meta=meta, R=R, p=p, sc=sc, kind=kind,
                        minutes=minutes, name=name, item_q=item_q, target_q=target_q, bonus=bonus, adv=adv,
                        thinker=None, defending=False)
    msg = ACTIONS.get(kind, do_check)(t)    # each handler returns None, or why the action is refused
    if msg:
        return refuse(msg)
    kind, minutes, name, thinker, defending = t.kind, t.minutes, t.name, t.thinker, t.defending

    state["clock"] += minutes
    if kind in ("travel", "rest", "search"):
        maybe_encounter(rng, state, meta, minutes, R)
    # hostile creatures that were already here act against a player who is doing something else
    if kind not in ("attack", "insight") and not R.refused:     # asking your skill takes no time at all
        for npc in hostile_present(state):
            if npc.get("fresh"):
                continue
            strike(save, state, meta, rng, get_foe(save, state, npc, meta), R, "THREAT", defending)
    for n in state["scene"]["npcs"]:
        n.pop("fresh", None)
    if p["hp"] <= 0:
        p["hp"] = 0
        state["game_over"] = True
        R.lines.append(f"[RESULT] {name} has FALLEN.")
        R.events.append((state["clock"], state["location"], f"{name} fell at {state['location']}."))
    else:
        offer_evolution(state, meta, R)
        advisor_notices(save, state, meta, R)
    here = {n["name"] for n in sc["npcs"]} | ({f"the trader at {scene.shop_here(sc)['name']}"} if scene.shop_here(sc) else set())
    if thinker in here and not state["game_over"]:
        mem = state["npcs"].get(tracker.memory_key(state, thinker, state["location"]))
        R.thinker = (thinker, tracker.FEELINGS[mem["disposition"]] if mem else "does not know you")
        R.lines.append(f"[THOUGHT] {thinker} {R.thinker[1]}.")
    for f in R.facts:
        tracker.add_fact(state, f)
    return R


def do_look(t):
    R = t.R
    R.lines.append("[LOOK] The character takes in their surroundings.")


def do_search(t):
    state, action, rng, meta, R, p, sc = t.state, t.action, t.rng, t.meta, t.R, t.p, t.sc
    name, bonus = t.name, t.bonus
    hidden = [i for i in sc["items"] if i["hidden"]]
    if not hidden:
        R.lines.append("[SEARCH] The character searches carefully and finds nothing more of note.")
    else:
        r = dice.check(rng, p, "wis" if action["stat"] not in ("int", "wis") else action["stat"],
                       meta.get("search_difficulty", "medium"), bonus,
                       skill="Investigation" if action["stat"] == "int" else "Perception")
        R.lines.append("[SEARCH] " + r["line"])
        if r["success"]:
            for i in hidden:
                i["hidden"] = False
            names = ", ".join(i["name"] for i in hidden)
            R.lines.append(f"[RESULT] Found: {names}.")
            R.facts.append(f"{name} searched {state['location']} and found: {names}.")
        else:
            R.lines.append("[RESULT] Nothing is found.")


def do_take(t):
    state, meta, R, p, sc, name, item_q = t.state, t.meta, t.R, t.p, t.sc, t.name, t.item_q
    it = tracker.find(scene.visible_items(sc), item_q)
    if not it:
        if tracker.find(p["inventory"], item_q):
            return "You already have that."
        return f"There is no '{item_q}' here to take."
    sc["items"].remove(it)
    tracker.add_item(p["inventory"], it["name"], 1, it["desc"])
    R.lines.append(f"[TAKE] {name} picks up the {it['name']}. It is now in the inventory.")
    R.facts.append(f"{name} took the {it['name']}.")
    equip(p, meta, it["name"], R, auto=True)
    pl, done = tracker.progress(state, "obtain", it["name"])
    finish_quests(state, pl, done, R, meta)


def do_drop(t):
    state, R, p, sc, name, item_q = t.state, t.R, t.p, t.sc, t.name, t.item_q
    it = tracker.find(p["inventory"], item_q)
    if not it:
        return f"You do not have '{item_q}'."
    tracker.remove_item(p["inventory"], it["name"])
    sc["items"].append({"name": it["name"], "desc": it.get("desc", ""), "hidden": False})
    R.lines.append(f"[DROP] {name} puts down the {it['name']}.")
    R.facts.append(f"{name} dropped the {it['name']} at {state['location']}.")


def do_use(t):
    meta, R, p, name, item_q = t.meta, t.R, t.p, t.name, t.item_q
    it = tracker.find(p["inventory"], item_q)
    if not it:
        return f"You do not have '{item_q}'."
    heal = (it.get("effect") or {}).get("heal") or world.item_stats(meta, it["name"]).get("heal")
    if heal and p["hp"] >= p["max_hp"]:
        return f"You are already at full health; the {it['name']} would be wasted."
    if heal:
        p["hp"] = min(p["max_hp"], p["hp"] + heal)
        tracker.remove_item(p["inventory"], it["name"])
        R.lines.append(f"[USE] {name} uses the {it['name']}. HP is now {p['hp']}/{p['max_hp']}.")
    else:
        R.lines.append(f"[USE] {name} uses the {it['name']}. It has no special mechanical effect.")


def do_talk(t):
    state, meta, R, sc, name, target_q = t.state, t.meta, t.R, t.sc, t.name, t.target_q
    npc, shop = tracker.find(sc["npcs"], target_q), scene.shop_here(sc)
    trader = bool(shop) and (tracker.name_match(target_q, shop["name"]) or scene.has_trade(meta, target_q, ""))
    if target_q.lower() == "none" and not npc:      # words said to no one by name (Say mode): the engine picks who hears
        last = sc.get("talking_to") or ""
        npc = tracker.find_exact(sc["npcs"], last) if last else None
        trader = bool(shop) and last == f"the trader at {shop['name']}"
        if not npc and not trader:
            if len(sc["npcs"]) > 1:
                return ("Say it to whom? Here: " + ", ".join(n["name"] for n in sc["npcs"])
                              + ". Start with their name, for example: Gobta, where is the guild?")
            npc = sc["npcs"][0] if sc["npcs"] else None
    if npc:
        who = npc["name"]
    elif trader:                                    # "ask the vendor" at a market stall: someone is working it
        who = shop["name"] if any(n["name"] == shop["name"] for n in sc["npcs"]) else f"the trader at {shop['name']}"
    elif target_q.lower() == "none":
        who = None                                  # nobody is here: the words are said aloud to no one
    else:
        return f"There is no '{target_q}' here to talk to."
    if who is None:
        R.lines.append(f"[TALK] {name} speaks aloud. No one is here to answer.")
    else:
        R.lines.append(f"[TALK] {name} speaks with {who}.")
        t.thinker, sc["talking_to"] = who, who
        if shop and who in (shop["name"], f"the trader at {shop['name']}"):    # binding, so they cannot deny their own stock
            R.lines.append(f"[TRADE] {who} sells exactly: "
                           + ", ".join(f"{w['name']} ({w['price']} coins)" for w in shop["wares"]) + ". Nothing else.")
        R.facts.append(f"{name} spoke with {who}.")
        tracker.remember(state, who, state["location"], 1, "you talked with them", cap=1)
        pl, done = tracker.progress(state, "talk", who)
        finish_quests(state, pl, done, R, meta)


def do_help(t):
    state, R, sc, name, target_q = t.state, t.R, t.sc, t.name, t.target_q
    npc = tracker.find(sc["npcs"], target_q)
    if not npc:
        return f"There is no '{target_q}' here to help."
    if npc["hostile"]:
        return f"{npc['name']} is hostile and will not accept your help."
    R.lines.append(f"[HELP] {name} helps {npc['name']}.")
    t.thinker = npc["name"]
    R.facts.append(f"{name} helped {npc['name']}.")
    tracker.remember(state, npc["name"], state["location"], 1, "you helped them")


def do_attack(t):
    save, state, rng, meta, R, p, sc = t.save, t.state, t.rng, t.meta, t.R, t.p, t.sc
    name, target_q, bonus = t.name, t.target_q, t.bonus
    npc = tracker.find(sc["npcs"], target_q)
    if not npc:
        return f"There is no '{target_q}' here to attack."
    foe = get_foe(save, state, npc, meta)
    t.thinker = npc["name"]
    r = dice.attack(rng, fighter(p, meta), foe, bonus)
    R.lines.append("[ATTACK] " + r["line"])
    if r["hit"]:
        foe["hp"] -= r["damage"]
    if npc.get("companion"):
        tracker.remember(state, npc["name"], state["location"], -3, "you attacked them")
        leave_party(state, npc["name"])
        R.lines.append(f"[PARTY] {npc['name']} leaves you.")
        R.facts.append(f"{npc['name']} left {name}'s side after being attacked.")
    else:
        tracker.remember(state, npc["name"], state["location"], -3, "you attacked them")
    npc["hostile"] = True
    for ally in party_here(state):            # your companions fight the one you fight
        if foe["hp"] <= 0:
            break
        a = dice.attack(rng, get_foe(save, state, ally, meta), foe)
        R.lines.append("[ALLY] " + a["line"])
        if a["hit"]:
            foe["hp"] -= a["damage"]
    if foe["hp"] <= 0:
        foe["hp"] = 0
        sc["npcs"].remove(npc)
        key = tracker.npc_key(foe["name"], state["location"])
        if key != foe["name"]:
            state["npcs"].pop(key, None)        # a dead nobody: the next "wild beast" here is a new one
        elif foe["name"] not in state["dead"]:
            state["dead"].append(foe["name"])   # only named people stay dead in the story
        state["foes"].pop(foe["name"], None)
        R.lines.append(f"[RESULT] {foe['name']} is DEFEATED.")
        R.facts.append(f"{name} defeated {foe['name']} at {state['location']}.")
        R.events.append((state["clock"], state["location"], f"{foe['name']} was killed by {name}."))
        reap(state, meta, foe, R)
        award_xp(p, 20 * foe["level"], R.lines, meta)
        drop_loot(save, rng, meta, foe["name"], sc, R, p)
        pl, done = tracker.progress(state, "kill", foe["name"])
        finish_quests(state, pl, done, R, meta)
    else:
        R.lines.append(f"[RESULT] {foe['name']} HP {foe['hp']}/{foe['max_hp']}.")
        hp = p["hp"]
        strike(save, state, meta, rng, foe, R, "COUNTER")
        if p["hp"] != hp or not party_here(state):
            R.lines.append(f"[RESULT] {name} HP {max(p['hp'], 0)}/{p['max_hp']}.")
        state["foes"][foe["name"]] = foe["hp"]


def do_travel(t):
    save, state, action, rng, meta, R, p, sc = t.save, t.state, t.action, t.rng, t.meta, t.R, t.p, t.sc
    kind, minutes, name, target_q, bonus = t.kind, t.minutes, t.name, t.target_q, t.bonus
    dest = action["destination"] if action["destination"] else target_q
    ex = scene.match_exit(sc, dest)
    card = None if ex else save.index().find(dest)
    if card and card["kind"] != "location":
        card = None
    if not ex and not card and config.ONLINE_LOOKUP and dest and looks_like_name(action["raw"], dest):
        found = wiki.research(save, dest, interactive=False)
        card = found if found and found["kind"] == "location" else None
    if not ex and not card:
        exits = ", ".join(e["label"] for e in sc["exits"]) or "none"
        return f"You do not know a way to '{dest}' from here. Exits: {exits}. You can also name a known place."
    new_loc = ex["leads_to"] if ex else card["name"]
    here = map_place(meta, state, state["location"])        # world.json `geography`: real travel times
    there = world.map_name(meta, new_loc) or (here if ex else map_place(meta, state, new_loc))  # an exit off the map stays here
    hours = world.travel_hours(meta, here, there) if here and there and here != there else None
    minutes = round(hours * 60) if hours else 30 if ex else TIME_COST["travel"]
    foes = [get_foe(save, state, n, meta) for n in hostile_present(state) if not n.get("fresh")]
    if foes:
        foe = max(foes, key=lambda f: f["power"])
        r = dice.check(rng, p, "dex", escape_difficulty(p, foe), bonus, skill="Acrobatics")
        R.lines.append(f"[ESCAPE] {name} tries to get away from {foe['name']}: " + r["line"])
        if not r["success"]:
            R.lines.append(f"[RESULT] {foe['name']} cuts off the escape. {name} is still here.")
            R.facts.append(f"{name} failed to escape from {foe['name']} at {state['location']}.")
            kind, minutes = "escape", 2         # not "travel": no new scene, and the hostiles strike below
    if kind == "travel":
        tracker.place(state, state["location"])["last_visit"] = state["clock"]      # you leave now
        if there and not world.map_name(meta, new_loc):
            tracker.place(state, new_loc)["within"] = there     # a part of a place on the map
        state["location"] = new_loc
        events = absence_events(rng, state, meta, new_loc, state["clock"] + minutes, R)
        new_scene(save, state, meta, rng, new_loc, events)
        took = f"{minutes // 1440}d {minutes % 1440 // 60}h" if minutes >= 1440 else f"{minutes // 60}h {minutes % 60:02d}m"
        R.lines.append(f"[TRAVEL] {name} goes to {new_loc} ({took}).")
        R.facts.append(f"{name} traveled to {new_loc}.")
        pl, done = tracker.progress(state, "reach", new_loc)
        finish_quests(state, pl, done, R, meta)
    t.kind, t.minutes = kind, minutes        # a failed escape is not travel


def do_rest(t):
    state, meta, R, p, minutes, name = t.state, t.meta, t.R, t.p, t.minutes, t.name
    if hostile_present(state):
        return "You cannot rest while something hostile is here."
    p["hp"] = p["max_hp"]
    for c in state["party"]:
        state["foes"].pop(c["name"], None)          # companions recover too
    R.lines.append(f"[REST] {minutes // 60} hours pass. HP fully restored"
                   + (" for you and your companions." if state["party"] else "."))
    if p.get("drained"):                            # magicules spent on naming come back
        p["power"] += p.pop("drained")
        if meta.get("power", {}).get("mode") == "log":
            p["tier"] = world.tier_of(meta, p["power"])
        R.lines.append(f"[REST] {name}'s magicules recover: {ui.power_text(meta, p)}.")
    R.facts.append(f"{name} rested at {state['location']}.")


def do_trade(t):
    state, meta, R, p, sc, kind, name, item_q = t.state, t.meta, t.R, t.p, t.sc, t.kind, t.name, t.item_q
    shop = scene.shop_here(sc)
    if not shop:
        return "No one here buys or sells goods."
    if kind == "buy":
        ware = tracker.find(shop["wares"], item_q)
        if not ware:
            return (f"No '{item_q}' is sold here. For sale: "
                          + ", ".join(f"{w['name']} ({w['price']} coins)" for w in shop["wares"]) + ".")
        if p["coins"] < ware["price"]:
            return f"The {ware['name']} costs {ware['price']} coins and you have {p['coins']}."
        p["coins"] -= ware["price"]
        tracker.add_item(p["inventory"], ware["name"], 1, ware["desc"], ware.get("effect"))
        R.lines.append(f"[BUY] {name} buys the {ware['name']} from {shop['name']} for {ware['price']} coins. "
                       f"Coins left: {p['coins']}.")
        equip(p, meta, ware["name"], R, auto=True)
        R.facts.append(f"{name} bought the {ware['name']} for {ware['price']} coins at {state['location']}.")
    else:
        it = tracker.find(p["inventory"], item_q)
        if not it:
            return f"You do not have '{item_q}'."
        ware = tracker.find_exact(shop["wares"], it["name"])     # a plain "stone" never sells as a "magic stone"
        if not ware:
            return f"No one here will buy the {it['name']}."
        price = max(1, int(ware["price"] * SELL_RATE))
        tracker.remove_item(p["inventory"], it["name"])
        p["coins"] += price
        R.lines.append(f"[SELL] {name} sells the {it['name']} to {shop['name']} for {price} coins. "
                       f"Coins now: {p['coins']}.")
        R.facts.append(f"{name} sold the {it['name']} for {price} coins at {state['location']}.")


def do_recruit(t):
    state, meta, R, sc, name, target_q = t.state, t.meta, t.R, t.sc, t.name, t.target_q
    cfg = meta.get("party")
    if not cfg:
        return "No one can travel with you in this world."
    npc = tracker.find(sc["npcs"], target_q)
    if not npc:
        return f"There is no '{target_q}' here."
    if npc.get("companion"):
        return f"{npc['name']} is already traveling with you."
    if npc["hostile"]:
        return f"{npc['name']} is hostile and will not follow you."
    mem = state["npcs"].get(tracker.memory_key(state, npc["name"], state["location"]))
    if not mem or mem["disposition"] < cfg.get("min_disposition", 3):
        feel = tracker.FEELINGS[mem["disposition"]] if mem else "does not know you"
        return f"{npc['name']} {feel} and will not join you yet. Help them, or finish their jobs."
    if len(state["party"]) >= cfg.get("max", 3):
        return f"Your party is full ({cfg.get('max', 3)}). Dismiss someone first."
    npc["companion"] = True
    state["party"].append({"name": npc["name"], "desc": npc.get("desc", ""), "power": npc.get("power"),
                           "joined": state["clock"], "key": tracker.npc_key(npc["name"], state["location"])})
    tracker.remember(state, npc["name"], state["location"], 0, "joined you")
    R.lines.append(f"[PARTY] {npc['name']} joins you, and will travel and fight at {name}'s side from now on.")
    R.facts.append(f"{npc['name']} joined {name} at {state['location']}.")
    t.thinker = npc["name"]


def do_name(t):
    save, state, action, meta, R, p, sc = t.save, t.state, t.action, t.meta, t.R, t.p, t.sc
    name, target_q = t.name, t.target_q
    if not meta.get("naming"):
        return "Names hold no special power in this world."
    npc = tracker.find(sc["npcs"], target_q)
    if not npc:
        return f"There is no '{target_q}' here to name."
    if npc["hostile"]:
        return f"{npc['name']} is hostile and will not accept a name from you."
    if tracker.is_named(npc["name"]):
        return f"{npc['name']} already has a name. A name is almost never overwritten."
    new = given_name(action.get("new_name"))
    if not new:
        return "Say the name you give, for example: I name the goblin Gobzo."
    taken = ({p["name"].lower()} | {c["name"].lower() for c in save.index().cards}
             | {s["name"].lower() for s in state["subordinates"]} | {n["name"].lower() for n in sc["npcs"]})
    if new.lower() in taken:
        return f"The name {new} already belongs to someone."
    err = name_npc(save, state, meta, npc, new, R)
    if err:
        return err
    t.thinker = new


def do_be_named(t):
    save, state, rng, meta, R, p, sc = t.save, t.state, t.rng, t.meta, t.R, t.p, t.sc
    minutes, name, target_q = t.minutes, t.name, t.target_q
    cfg = meta.get("naming")
    if not cfg:
        return "Names hold no special power in this world."
    npc = tracker.find(sc["npcs"], target_q)
    if not npc:
        return f"There is no '{target_q}' here."
    if npc["hostile"]:
        return f"{npc['name']} is hostile and will not name you."
    if not tracker.is_named(npc["name"]):
        return f"{npc['name']} has no name of their own to give one with power."
    if npc.get("subordinate"):
        return f"{npc['name']} is your subordinate; a subordinate cannot name their master."
    if p.get("named"):
        return f"You already carry a name given by {p['named']['by']}."
    mem = state["npcs"].get(tracker.memory_key(state, npc["name"], state["location"]))
    if not mem or mem["disposition"] < cfg.get("min_disposition", 2):
        feel = tracker.FEELINGS[mem["disposition"]] if mem else "does not know you"
        return f"{npc['name']} {feel} and will not name you yet."
    master = get_foe(save, state, npc, meta)["power"] >= p["power"] * cfg.get("master_ratio", 2)
    if p.get("nameless"):                       # the namer chooses; the engine checks it is a real, new name
        new = give_name(save, state, meta, npc, rng)
        if not new:
            return f"{npc['name']} cannot settle on a name for you yet."
        R.lines.append(f"[NAMING] {npc['name']} gives the {p['race']} with no name a name: {new}.")
        R.facts.append(f"{npc['name']} named the nameless {p['race']} {new}.")
        p["name"], name = new, new
        p.pop("nameless")
        R.lines.append(f"[WORLD VOICE] Name acquired: {new}.")
    p["named"] = {"by": npc["name"], "kind": "master" if master else "equal"}
    R.lines.append(f"[NAMING] {npc['name']} names {name}, " + (
        f"and the name binds {name} to them as their subordinate." if master else "as an equal."))
    grow_power(p, meta, int(p["power"] * float(cfg.get("power_mult" if master else "equal_mult", 1))), R.lines)
    evo = next((e for e in open_evolutions(state, meta) if e.get("requires_named") and qualifies(state, e)), None)
    if evo and cfg.get("evolve_on_naming"):     # like the named goblins: the body changes in a deep sleep
        sleep = int(cfg.get("evolve_sleep_minutes") or 0)
        if sleep:
            R.lines.append(f"[WORLD VOICE] Evolution begins. {name} falls into a deep sleep "
                           f"({sleep // 60}h {sleep % 60:02d}m).")
            minutes += sleep
        evolve(state, meta, rng, evo, R)
        R.pins.extend(c["id"] for c in [save.index().find(p["race"])] if c and c["kind"] == "race")
    tracker.remember(state, npc["name"], state["location"], 1, "gave you your name")
    R.facts.append(f"{npc['name']} named {name}" + (f"; {name} is now {npc['name']}'s subordinate." if master
                                                    else " as an equal."))
    t.thinker = npc["name"]
    t.name, t.minutes = name, minutes        # a new name; the evolution sleep


def do_dismiss(t):
    state, R, name, target_q = t.state, t.R, t.name, t.target_q
    c = tracker.find(state["party"], target_q)
    if not c:
        return (f"'{target_q}' is not traveling with you."
                      + (f" Companions: {', '.join(c['name'] for c in state['party'])}." if state["party"] else ""))
    tracker.remember(state, c["name"], state["location"], 0, "you sent them away")
    leave_party(state, c["name"])
    for s in state["subordinates"]:
        if s["name"] == c["name"]:
            s["home"] = state["location"]          # a subordinate waits where you leave them
    R.lines.append(f"[PARTY] {c['name']} parts ways with you and stays here.")
    R.facts.append(f"{c['name']} parted ways with {name} at {state['location']}.")
    t.thinker = c["name"]


def do_equip(t):
    meta, R, p, item_q = t.meta, t.R, t.p, t.item_q
    it = tracker.find(p["inventory"], item_q)
    if not it:
        return f"You do not have '{item_q}'."
    if not equip(p, meta, it["name"], R):
        return f"The {it['name']} is not a weapon or armor."


def do_unequip(t):
    meta, R, p, name, item_q = t.meta, t.R, t.p, t.name, t.item_q
    worn = [(s, g) for s in SLOTS for g in [gear(p, meta, s)] if g
            and (item_q.lower() == "none" or tracker.name_match(item_q, g[0]))]
    if not worn:
        return "You have nothing like that equipped."
    slot, (thing, _) = worn[0]
    p["equipped"].pop(slot, None)
    R.lines.append(f"[EQUIP] {name} puts away the {thing}.")


def do_defend(t):
    state, R, name = t.state, t.R, t.name
    if not hostile_present(state):
        return "Nothing here is attacking you."
    t.defending = True
    R.lines.append(f"[DEFEND] {name} raises their guard (+{DEFEND_AC} AC against the attacks that come now).")


def do_insight(t):
    save, state, action, meta, R, target_q, adv = t.save, t.state, t.action, t.meta, t.R, t.target_q, t.adv
    if not adv:
        return "You have no skill that analyzes things for you. Try looking around or searching."
    analyze(save, state, meta, adv[0], target_q, R, action.get("raw", ""))


def do_evolve(t):
    state, rng, meta, R, name, target_q = t.state, t.rng, t.meta, t.R, t.name, t.target_q
    known = open_evolutions(state, meta)
    ready = [e for e in known if qualifies(state, e)]
    wanted = tracker.find(known, target_q, key="to") if target_q.lower() != "none" else None
    if wanted:                                  # one goal can have several paths (a name, or a magic stone)
        wanted = next((e for e in ready if e["to"] == wanted["to"]), wanted)
    if not ready or (wanted and wanted not in ready):
        return ("You do not meet the conditions to evolve."
                      + (" " + "; ".join(needs_text(e, meta, state) for e in known) + "." if known else ""))
    evolve(state, meta, rng, wanted or ready[0], R)


def do_quest(t):
    save, state, rng, meta, R, name = t.save, t.state, t.rng, t.meta, t.R, t.name
    if not scene.can_offer_quest(meta, state):
        return "No one here is offering work. Quests come from towns, guilds and the people in them."
    if len(tracker.active(state)) >= config.MAX_ACTIVE_QUESTS:
        return f"You already have {config.MAX_ACTIVE_QUESTS} active quests. Finish one first."
    q = make_quest(save, state, meta, rng)
    if not q:
        return "There is no work available right now."
    q["giver_at"] = state["location"]
    tracker.remember(state, q["giver"], state["location"], 0, f"gave you the job '{q['title']}'")
    R.lines.append(f"[QUEST] New quest: '{q['title']}' from {q['giver']}: {q['summary']} Go to {q['location']}.")
    R.facts.append(f"{name} accepted the quest '{q['title']}' from {q['giver']}.")


def do_check(t):
    action, rng, R, p, kind, bonus = t.action, t.rng, t.R, t.p, t.kind, t.bonus
    if kind == "check" or action["difficulty"] in ("very_hard", "impossible"):
        r = dice.check(rng, p, action["stat"], action["difficulty"], bonus, skill=dice.skill_for(action.get("raw", "")))
        R.lines.append("[CHECK] " + r["line"])
    else:
        R.lines.append("[ACTION] A simple, harmless act. It succeeds and nothing else changes.")


ACTIONS = {           # one handler per kind of action; check and other go to do_check
    "look": do_look, "search": do_search, "take": do_take, "drop": do_drop, "use": do_use, "talk": do_talk,
    "help": do_help, "attack": do_attack, "travel": do_travel, "rest": do_rest, "buy": do_trade,
    "sell": do_trade, "recruit": do_recruit, "name": do_name, "be_named": do_be_named, "dismiss": do_dismiss,
    "equip": do_equip, "unequip": do_unequip, "defend": do_defend, "insight": do_insight, "evolve": do_evolve,
    "quest": do_quest
}


QUESTION = re.compile(r"\?\s*$|^\W*(?:what|where|how|who|why|when|which|can|could|should|am|is|are|do|does)\b", re.I)
ASKING = re.compile(r"\?\s*$|^\W*(?:what|where|how|who|why|which)\b", re.I)    # surely a question ("do it" is not)


def fragment(text, action, state):
    """A bare noun ("sword", "the guild", "Gobta"): every word typed is part of a name (what the action is
    about, or something here or in your pack), so there is no verb and no intent, whatever the director
    made of it."""
    sc = state.get("scene") or {"features": [], "items": [], "npcs": [], "exits": []}
    names = [action.get(f) or "" for f in ("target", "item", "skill", "destination")]
    names += [state["location"], *sc["features"], *(n["name"] for n in sc["npcs"]),
              *(i["name"] for i in scene.visible_items(sc)), *(f"{e['label']} {e['leads_to']}" for e in sc["exits"]),
              *(i["name"] for i in state["player"]["inventory"])]
    words = set(tracker.tokens(text))
    return bool(words) and words <= set().union(*map(tracker.tokens, names))


def read_action(state, meta, text):
    """The player's text as one action: the director model's reading, then the engine's own corrections:
    a question put to an advisor skill, and a fragment, which never acts (the owner's rule)."""
    action = parse_action(state, text)
    if action["kind"] in ("unclear", "talk", "check", "other", "look") and asks_advisor(state, meta, action):
        action["kind"] = "insight"
        if action["target"].lower() == "none":              # "Raphael, what is that beast?": the question is the target
            action["target"] = re.sub(re.escape(advisor(state, meta)[0]), " ", text, flags=re.I).strip(" ,.!?\"'")
    if action["kind"] not in STANDALONE and fragment(text, action, state):
        action["kind"] = "unclear"                          # "potion" never drinks your potion
    nothing = all((action.get(f) or "none").lower() == "none" for f in ("target", "item", "destination", "skill"))
    if (advisor(state, meta) and ASKING.search(text) and '"' not in text
            and (action["kind"] in ("unclear", "other", "look") or (action["kind"] == "talk" and action["target"].lower() == "none"))):
        action["kind"] = "insight"                          # with an advisor skill, a question goes to it unasked
    elif nothing and (action["kind"] == "other" and QUESTION.search(text)
                      or action["kind"] == "check" and dict(TOPICS)["guide"].search(text)):
        action["kind"] = "unclear"                          # "what can i do?" gets the list of what you can do
    return action
