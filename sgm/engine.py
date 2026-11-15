"""The turn loop. The engine decides what happens; the LLM only describes it.

    player text -> read it as ONE action (director model, JSON)
                -> check it against the scene, inventory and quests (engine)
                -> resolve with dice and update the state (engine)
                -> narrate the binding result (narrator model), then audit the narration
                -> save (engine)

Anything the player attempts that the game state does not support is refused by the engine
before the narrator is ever asked to write a word. That is what stops invented events."""
import math
import random
import re

import time

import httpx

from . import audit, config, debuglog, dice, llm, scene, tracker, ui, wiki, world

OPENING = "[The story begins.]"
TIME_COST = {"attack": 5, "check": 10, "talk": 10, "help": 30, "travel": 240, "rest": 480, "search": 20, "look": 1,
             "take": 1, "drop": 1, "use": 1, "quest": 15, "buy": 5, "sell": 5, "evolve": 60, "insight": 0, "recruit": 10, "dismiss": 5,
             "equip": 1, "unequip": 1, "defend": 1, "name": 10, "be_named": 10, "other": 10}
SELL_RATE = 0.5      # traders pay half the listed price
DEFEND_AC = 5        # a raised guard: worth one power tier against the attacks that come right after
SLOTS = world.SLOTS
SKILL_KINDS = ("attack", "check", "search", "other", "insight")    # actions where naming a skill means using it
GENERAL = {"here", "place", "area", "surroundings", "around", "situation", "everything", "room"}
ADVISOR_TEXT = re.compile(r"《[^》]*》|^⟐.*$", re.M)     # the advisor's words: written by the engine, never imitated
# Everything the engine wrote into a saved narration (the advisor, people's thoughts, your own spoken line).
# Kept out of the narrator's style reference: it copies what it sees there.
ENGINE_WRITTEN = re.compile(r'《[^》]*》|^⟐.*$|^\(.+? thinks?: .*\)\s*$|^You say, ".*"\s*$', re.M)
KINDS = list(TIME_COST) + ["unclear"]
# Kinds where one bare word can be the whole action ("north", "rest", "defend"). Any other kind needs a verb.
STANDALONE = ("travel", "look", "search", "rest", "defend", "quest", "evolve", "insight", "unclear")

# No free-text field: the director used to write a whole story into a "summary" that nothing read, which was
# most of the time spent reading the action, and a tenth of the reads ran out of tokens (Phase 1 playtest).
ACTION_SCHEMA = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": KINDS},
        "target": {"type": "string"},
        "item": {"type": "string"},
        "stat": {"type": "string", "enum": dice.STATS},
        "difficulty": {"type": "string", "enum": list(dice.DC_TABLE)},
        "destination": {"type": "string"},
        "skill": {"type": "string"},
        "new_name": {"type": "string"},
    },
    "required": ["kind", "target", "item", "stat", "difficulty", "destination", "skill", "new_name"],
}

PARSER_PROMPT = """You turn a player's text into ONE action for a text RPG engine. The text is only an ATTEMPT.
kind:
 attack = try to harm a person or creature
 check = a risky or uncertain act that is not combat (sneak, climb, persuade, use a power)
 talk = speak with a person or creature
 help = assist or do a favor for a person present (target: who)
 travel = go somewhere (one of the exits, or a named place)
 rest = sleep or wait for hours
 search = look carefully for hidden things
 look = look around or examine the surroundings
 take = pick up an item   drop = put an item down   use = use or consume an item the player holds
 quest = ask for work, a job or a quest
 buy = buy an item from the trader here   sell = sell an item the player holds to the trader here
 equip = wield a weapon or put on armor the player holds (item: which)   unequip = put it away again
 defend = guard, block, parry, dodge or brace against an attack instead of attacking
 evolve = accept an evolution or an awakening (target: what to become, if named)
 name = give a name to a person or creature present (target: who; new_name: the name given)
 be_named = ask a person present to give the player character a name (target: who)
 recruit = ask someone present to join the player and travel with them   dismiss = send a companion away (target: who)
 insight = ask one of the character's own skills a question (speaking to a skill counts), or ask to analyze or identify someone or something (target: what it is about)
 other = a harmless act that fits nothing else
 unclear = a fragment or bare noun with no clear intent, a question about the game, or anything you cannot turn into one action (a question to one of the character's own skills is insight, not unclear)
Examples: "sword" -> unclear | "north" -> travel, destination "north" | "i look around" -> look | "grab the knife" -> take, item "knife" | "ask the guard about the road" -> talk, target "guard" | "i punch the wolf" -> attack, target "wolf" | "i raise my shield" -> defend | "draw my sword" -> equip, item "sword" | "i buy a potion" -> buy, item "potion" | "analyze the wolf" -> insight, target "wolf" | "come with me, Gobta" -> recruit, target "Gobta" | "i become a god" -> other, difficulty impossible | "I evolve into a Hobgoblin" -> evolve, target "Hobgoblin" | "I begin the Harvest Festival" -> evolve, target "True Demon Lord" | "I name the goblin Gobzo" -> name, target "goblin", new_name "Gobzo" | "Rimuru, will you name me?" -> be_named, target "Rimuru"
target: the person or creature involved, copied from the PRESENT list when possible, else "none". item: the object involved, copied from ITEMS, the trader's wares or INVENTORY when possible, else "none".
skill: the named skill or power the player uses or speaks to, written as the player wrote it (even one the character does not have), else "none".
new_name: for name, the name the player gives, else "none".
difficulty: how hard this is for THIS character. If they lack the powers or skills, use very_hard or impossible.
Reply with JSON only.

CHARACTER: {sheet}
{scene}
INVENTORY: {inventory}"""

NARRATOR_PROMPT = """You are the narrator of an anime text adventure. You describe; you never decide.
RULES:
- Second person, present tense, one or two short paragraphs.
- The ENGINE RESULT is binding. Narrate exactly what it says and nothing more.
- Describe ONLY things listed under SCENE, INVENTORY, CARDS and RECENT FACTS. Do not invent characters, creatures, objects, places, discoveries, rewards, quests, injuries, sounds that signal events, or arrivals.
- Do not let time pass or move the story forward. No new scene, no cliffhanger, no sudden event.
- If the engine result is only looking around or a refusal, describe what the character perceives from the SCENE facts. Nothing new happens.
- Never mention items that are not listed. Never reveal anything hidden.
- CARDS are background lore, not presence. Only people and creatures listed under SCENE are physically here.
- Characters may speak only about facts in CARDS or SCENE. They never offer quests, items, rewards or training unless the engine result says so.
- Never write the player's thoughts, decisions, feelings or extra actions. End on the moment right after the attempt.
- Address the player character as "you". Never call them by name in the narration (other characters may say it aloud).
- Spoken words go in double quotes. Never write words for the player character: the game writes what they say (PLAYER SAID).
- People present speak and act the way their CARDS describe them (personality, manner of speech, loyalties).
- People treat the player the way PEOPLE HERE says they feel. Someone who has never met the player does not know them."""

THOUGHT_PROMPT = """You write the private thought of one character in an anime text adventure.
Write ONE short sentence, at most 20 words: what {who} privately thinks right now about the player or about what just happened.
- It fits how they feel: {who} {feeling}.
- First person ("I", "me"), present tense, in their own voice. Never their own name, never "he" or "she" about themselves. No quotation marks, no name tag, nothing else.
- The form (not the content): This stranger fights far better than I expected. / I hope they do not notice my hands shaking.
- Use only the facts below. No plans, secrets, hidden things, and no new people, places, objects or events.

WHO THEY ARE: {card}
THE PLAYER: {player}
WHAT JUST HAPPENED: {result}"""

QUEST_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"}, "giver": {"type": "string"}, "summary": {"type": "string"},
        "goal_type": {"type": "string", "enum": ["kill", "obtain", "talk"]},
        "goal_target": {"type": "string"}, "reward_xp": {"type": "integer"},
    },
    "required": ["title", "giver", "summary", "goal_type", "goal_target", "reward_xp"],
}
QUEST_PROMPT = """Write one small job for a text adventure.
The job is posted at: {place}. It sends the player to: {dest}.
Destination description: {desc}
World: {world}
goal_type: kill (a hostile creature or bandit at the destination), obtain (an object to retrieve there) or talk (find and speak to a person there).
goal_target: a generic unnamed noun phrase, never a proper name (for example "a bandit lookout", "a lost ledger", "a stranded merchant").
giver: a generic unnamed person (for example "a guild clerk").
summary: one or two sentences under 200 characters. reward_xp: a whole number from 10 to 60.
Reply with JSON only."""


class Result:
    def __init__(self):
        self.lines, self.events, self.facts, self.refused = [], [], [], False
        self.pins = []          # story cards the narrator must see this turn (a skill used, a name asked about)
        self.thinker = None     # (name, how they feel): the person this turn was aimed at, who gets a thought
        self.lead = ""          # engine-written story text shown before the narration (a world's opening)


def looks_like_name(text, target):
    m = re.search(re.escape(target), text, re.I)
    return bool(m) and m.group(0)[:1].isupper()


def grow_power(p, meta, new_power, lines):
    """Set the player's power; the World Voice announces the increase and any new rank."""
    pw = meta.get("power", {})
    old_power, old_rank = p["power"], world.rank_of(meta, p["power"])
    p["power"] = new_power
    if pw.get("mode") == "log":
        p["tier"] = world.tier_of(meta, p["power"])
    unit = pw.get("unit_name") or pw.get("unit", "Power")
    lines.append(f"[WORLD VOICE] {unit} increased from {old_power:,} to {p['power']:,}.")
    new_rank = world.rank_of(meta, p["power"])
    if new_rank and new_rank != old_rank:
        lines.append(f"[WORLD VOICE] Rank increased to {new_rank}.")


def award_xp(p, amount, lines, meta=None):
    """Give XP and handle level-ups. In worlds with a `progression` setting, each level-up also
    multiplies the player's power (EP) and the World Voice announces it."""
    meta = meta or {}
    growth = (meta.get("progression") or {}).get("power_growth_per_level")
    p["xp"] += amount
    lines.append(f"[XP] +{amount} XP.")
    while p["xp"] >= 100 * p["level"]:
        p["xp"] -= 100 * p["level"]
        p["level"] += 1
        hp_gain = max(1, 5 + dice.mod(p["stats"]["con"]))
        p["max_hp"] += hp_gain
        p["hp"] += hp_gain
        lines.append(f"[LEVEL UP] {p['name']} is now level {p['level']} (+{hp_gain} max HP).")
        if growth and p.get("power"):            # a class with "growth" (world.json starting_kits) grows faster
            grow_power(p, meta, int(p["power"] * (1 + (growth - 1) * p.get("growth", 1.0))), lines)


# ---------------------------------------------------------------- evolutions
def evolution_table(meta):
    return {k.lower(): v for k, v in (meta.get("evolutions") or {}).items()}


def fits(p, e):
    """An evolution limited to some genders (Hobgoblin or Goblina) is open only to them."""
    g = e.get("requires_gender")
    return not g or not p.get("gender") or p["gender"] in g


def open_evolutions(state, meta):
    """What the player could become: the steps for their race (world.json `evolutions`, keyed by race; a race
    can have several, and several paths to the same one) and the awakenings open to every race
    (`awakenings`: the Harvest Festival, a Hero Egg's fusion). Whether they qualify yet is qualifies()."""
    p = state["player"]
    cls = (p.get("origin", {}).get("class") or "").lower()
    return [e for e in evolution_table(meta).get(p["race"].lower(), []) + (meta.get("awakenings") or [])
            if e.get("to") and fits(p, e) and (not e.get("requires_class") or cls == e["requires_class"].lower())
            and not (e.get("sets") == "class" and cls == e["to"].lower())]          # already awakened


def qualifies(state, e):
    """Every condition is checked by the engine; the narrator never decides this: power, an exact item, completed
    quests, a name given by someone far stronger (requires_named), gathered souls, and feats (victories over
    stronger foes)."""
    p = state["player"]
    done = sum(q["status"] == "completed" for q in state["quests"])
    return (p["power"] >= e.get("min_power", 0)
            and (not e.get("requires_item") or tracker.find_exact(p["inventory"], e["requires_item"]))
            and done >= int(e.get("requires_quest") or 0)
            and (not e.get("requires_named") or (p.get("named") or {}).get("kind") == "master")
            and p.get("souls", 0) >= int(e.get("requires_souls") or 0)
            and p.get("feats", 0) >= int(e.get("requires_feats") or 0))


def needs_text(e, meta):
    pw = meta.get("power", {})
    parts = [f"{pw.get('unit', 'power')} {e['min_power']:,}"] if e.get("min_power") else []
    if e.get("requires_item"):
        parts.append(f"a {e['requires_item']}")
    if e.get("requires_quest"):
        parts.append(f"{e['requires_quest']} completed quest{'s' if int(e['requires_quest']) != 1 else ''}")
    if e.get("requires_named"):
        parts.append("a name given by someone far stronger")
    if e.get("requires_souls"):
        parts.append(f"{int(e['requires_souls']):,} souls")
    if e.get("requires_feats"):
        n = int(e["requires_feats"])
        parts.append(f"{n} victor{'ies' if n != 1 else 'y'} over stronger foes")
    return f"{e['to']} needs " + (", ".join(parts) or "nothing more")


def final_race(meta, p):
    """Where the player's race line ends (the Harvest Festival's super evolution), and the skills on the way."""
    table, race, skills, seen = evolution_table(meta), p["race"], [], set()
    while race.lower() not in seen:
        seen.add(race.lower())
        step = next((e for e in table.get(race.lower(), []) if e.get("to") and fits(p, e)), None)
        if not step:
            break
        race = step["to"]
        skills += [step["skill"]] if step.get("skill") else []
    return race, skills


def evolve(state, meta, rng, evo, R):
    """Apply an evolution or awakening exactly as world.json describes it."""
    p, name = state["player"], state["player"]["name"]
    if evo.get("requires_item"):                # the item is used up by the evolution
        tracker.remove_item(p["inventory"], tracker.find_exact(p["inventory"], evo["requires_item"])["name"])
    if evo.get("requires_souls"):               # and the souls are offered up
        p["souls"] -= int(evo["requires_souls"])
    skills = [evo["skill"]] if evo.get("skill") else []
    if evo.get("sets") == "class":
        p["origin"]["class"] = evo["to"]
        R.lines.append(f"[WORLD VOICE] Awakening complete. {name} is now a {evo['to']}.")
        what = f"awakened as a {evo['to']}"
        if evo.get("race_to_final"):
            race, more = final_race(meta, p)
            skills = more + skills
            if race != p["race"]:
                R.lines.append(f"[WORLD VOICE] Super evolution. Race: {p['race']} -> {race}.")
                p["race"] = race
    else:
        what = f"evolved from {p['race']} into {evo['to']}"
        R.lines.append(f"[WORLD VOICE] Evolution complete. Race: {p['race']} -> {evo['to']}.")
        p["race"] = evo["to"]
    mult = evo.get("power_mult") or 1
    mult = round(rng.uniform(*mult), 1) if isinstance(mult, list) else float(mult)     # [4, 10]: talent decides
    new = int(p["power"] * mult) + int(evo.get("power_add") or 0)
    if new != p["power"]:
        grow_power(p, meta, new, R.lines)
    for s in skills:
        if s not in p["techniques"]:
            p["techniques"].append(s)
            R.lines.append(f"[WORLD VOICE] Skill acquired: {s}.")
    if evo.get("gifts"):
        give_gifts(state, meta, float(evo["gifts"]), R)
    R.facts.append(f"{name} {what}.")
    R.events.append((state["clock"], state["location"], f"{name} {what}."))


def offer_evolution(state, meta, R):
    """The World Voice speaks up once when the player first qualifies (and again only if the offer changes)."""
    names = list(dict.fromkeys(e["to"] for e in open_evolutions(state, meta) if qualifies(state, e)))
    if names and names != state.get("evolution_offer"):
        R.lines.append(f"[WORLD VOICE] The conditions for evolution into {' or '.join(names)} have been met. "
                       "Do you wish to evolve?")
    state["evolution_offer"] = names


# ---------------------------------------------------------------- naming (world.json `naming`)
NAME_RE = re.compile(r"^[A-Z][a-z'-]{1,15}(?: [A-Z][a-z'-]{1,15})?$")


def given_name(raw):
    """The name the player gives, tidied ("gobzo" -> "Gobzo"), or None if it is not a usable name."""
    raw = str(raw or "").strip().strip("\"'.!?")
    n = " ".join(w[:1].upper() + w[1:] for w in raw.split())
    return n if raw.lower() != "none" and NAME_RE.match(n) else None


def next_race(meta, race, named=False):
    """The step a subordinate takes: through a name (only steps that need one) or through a Gift (the first)."""
    steps = [e for e in evolution_table(meta).get((race or "").lower(), []) if e.get("to")]
    if named:
        steps = [e for e in steps if e.get("requires_named")]
    return steps[0] if steps else None


def sync_subordinate(state, s):
    """A subordinate's power and description, wherever the engine keeps them (party, scene)."""
    s["desc"] = f"{s.get('race') or 'a subordinate'}, named by {state['player']['name']}"
    for n in state.get("party", []) + ((state.get("scene") or {}).get("npcs") or []):
        if n["name"] == s["name"]:
            n["power"], n["desc"] = s["power"], s["desc"]


def give_gifts(state, meta, mult, R):
    """The Harvest Festival's Gifts: every living subordinate the player named grows stronger, and evolves if
    their race has a next step."""
    subs = [s for s in state.get("subordinates", []) if s["name"] not in state["dead"]]
    for s in subs:
        step = next_race(meta, s.get("race"))
        s["power"] = int((s.get("power") or 100) * mult)
        if step:
            s["race"] = step["to"]
            R.lines.append(f"[WORLD VOICE] Gift: {s['name']} evolves into {step['to']}.")
        sync_subordinate(state, s)
    if subs:
        R.lines.append(f"[WORLD VOICE] The Gifts have been distributed to {len(subs)} subordinate"
                       f"{'s' if len(subs) != 1 else ''}.")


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


def reap(state, meta, foe, R):
    """Defeating someone: their soul (world.json `souls`: one per `per_power` of their power) and, if they were
    stronger than you, a feat. Both count toward awakenings and some evolutions."""
    p = state["player"]
    per = (meta.get("souls") or {}).get("per_power")
    if per:
        gain = max(1, foe["power"] // per)
        p["souls"] = p.get("souls", 0) + gain
        R.lines.append(f"[SOULS] +{gain:,} soul{'s' if gain != 1 else ''} ({p['souls']:,} gathered).")
    if foe["tier"] > p["tier"]:
        p["feats"] = p.get("feats", 0) + 1
        R.lines.append(f"[FEAT] {p['name']} has defeated a stronger foe ({p['feats']} so far).")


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
        out.append("In a fight you can: attack <foe>, defend, use a potion, or run (go <exit>, an Agility roll).")
    shop = scene.shop_here(sc)
    if shop:
        out.append(f"For sale ({shop['name']}): " + ", ".join(f"{w['name']} {w['price']}" for w in shop["wares"]))
    out.append("Your inventory: " + (", ".join(i["name"] for i in state["player"]["inventory"]) or "nothing"))
    return out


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
    """Getting away from a fight is an Agility check; the stronger the foe, the harder.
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
    """The player as the dice see them: weapon bonus to hit and damage, armor (and a raised guard) on AC."""
    w, a = gear(p, meta, "weapon"), gear(p, meta, "armor")
    return dict(p, weapon=w[1] if w else 0, ac=p["ac"] + (a[1] if a else 0) + (DEFEND_AC if defending else 0))


def equip(p, meta, name, R, auto=False):
    """Ready a weapon or put on armor. auto: only into an empty slot (a newly bought or found item)."""
    st = world.item_stats(meta, name)
    slot = next((s for s, k in SLOTS.items() if st.get(k)), None)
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


# ---------------------------------------------------------------- advisor skills (Raphael and the like)
def advisor(state, meta):
    """The player's advisor skill from world.json `advisor_skills`, as (name, voice), or None.
    voice: {"answer": "Answer.", "warn": "Notice."}, the words it opens with."""
    for skill, voice in (meta.get("advisor_skills") or {}).items():
        if any(tracker.name_match(skill, t) for t in state["player"]["techniques"]):
            return skill, voice
    return None


def asks_advisor(state, meta, action):
    """"Talk to Raphael", "Raphael, what is that?": the advisor lives in your head, not in the scene."""
    adv = advisor(state, meta)     # not the parser's skill field: it names your skills even for ordinary talk
    return bool(adv) and (tracker.name_match(action.get("target") or "", adv[0])
                          or bool(re.match(r"\W*" + re.escape(adv[0]) + r"\b", action.get("raw", ""), re.I)))


def threat_text(meta, p, foe):
    return f"{foe['name']} has {ui.power_text(meta, foe)}, {verdict(foe['tier'] - p['tier'])}"


def analyze(save, state, meta, adv, target_q, R):
    """What the advisor skill knows. Every answer comes from the engine's state or a story card,
    so it is always right; that is what makes it a cheat code and not a guess."""
    p, sc = state["player"], state["scene"]
    seen = sc.setdefault("noticed", [])
    say = lambda s: R.lines.append(f"[INSIGHT] {adv} reports: {s}")
    q = target_q if target_q.lower() != "none" and not tracker.name_match(target_q, adv) else ""
    words = set(tracker.tokens(q))
    if not words or words & GENERAL:
        q = ""
    shop = scene.shop_here(sc)
    npc = about(q, sc["npcs"]) if q else None
    item = about(q, scene.visible_items(sc) + p["inventory"] + (shop["wares"] if shop else [])) if q and not npc else None
    card = save.index().find(q) if q and not npc and not item else None
    if card and not {t for t in tracker.tokens(card["name"]) if len(t) > 3} & words:
        card = None                     # "beast" is a keyword on the Lycanthrope card; that is not what was asked
    if npc:
        foe = get_foe(save, state, npc, meta)
        mem = state["npcs"].get(tracker.memory_key(state, npc["name"], state["location"]))
        c = save.index().find(npc["name"])
        say(threat_text(meta, p, foe) + (". It is hostile." if npc["hostile"] else ".")
            + (f" It {tracker.FEELINGS[mem['disposition']]}." if mem else " It has never met you.")
            + (" " + card_gist(c, 220) if c and c["kind"] in ("character", "race") else ""))
    elif item:
        ware = tracker.find_exact(shop["wares"], item["name"]) if shop else None
        say(f"{item['name']}: {item.get('desc') or 'nothing unusual'}."
            + (f" Heals {item['effect']['heal']} HP when used." if (item.get("effect") or {}).get("heal") else "")
            + (f" Sold here for {ware['price']} coins; the trader pays {max(1, int(ware['price'] * SELL_RATE))}." if ware else ""))
    elif card:
        say(f"{card['name']}: {card_gist(card, 320)}")
    elif q:
        say(f"no information on '{q}'.")
    else:                                                 # analyze everything here
        hidden = [i for i in sc["items"] if i["hidden"]]
        for i in hidden:
            i["hidden"] = False
        if hidden:
            names = ", ".join(i["name"] for i in hidden)
            say(f"concealed here: {names}.")
            R.facts.append(f"{adv} revealed {names} at {state['location']}.")
        for n in sc["npcs"]:
            say(threat_text(meta, p, get_foe(save, state, n, meta))
                + (". It is hostile." if n["hostile"] else ". Your companion." if n.get("companion") else "."))
            seen.append("threat:" + n["name"])
        for quest in tracker.active(state):
            nxt = next(o for o in quest["objectives"] if not o["done"])
            say(f"quest '{quest['title']}': next, {nxt['text'][0].lower() + nxt['text'][1:]}"
                + (f" at {quest['location']}." if nxt["type"] != "reach" else "."))
        for e in open_evolutions(state, meta):
            say(f"you can evolve into {e['to']} now." if qualifies(state, e) else needs_text(e, meta) + ".")
        if not R.lines:
            say("nothing of note here.")
        seen.append("hidden")


def about(q, entries):
    """The thing a question is about: a name match first, then the most shared words with a name or
    description ("what is that beast?" -> the predator described as "a huge scarred beast")."""
    hit = tracker.find(entries, q)
    if hit:
        return hit
    words = {w for w in tracker.tokens(q) if len(w) > 3}
    score, best = max(((len(words & set(tracker.tokens(e["name"] + " " + e.get("desc", "")))), e) for e in entries),
                      key=lambda s: s[0], default=(0, None))
    return best if score else None


def card_gist(card, limit):
    """A story card's text, condensed to whole sentences: what the advisor knows about a name."""
    return scene.trim_sentence(re.sub(r"\s+", " ", card["text"]).strip(), limit)


def advisor_speech(lines, meta):
    """The advisor skill's words, written by the engine from its INSIGHT lines in the world's voice
    ("Answer.", "Notice."), so they are always exactly right. The narrator never writes them."""
    blocks = []
    for line in lines:
        m = re.match(r"\[INSIGHT\] (.+?) (reports|warns): (.+)", line)
        if not m:
            continue
        name, how, text = m.groups()
        voice = (meta.get("advisor_skills") or {}).get(name) or {}
        sentence = text[0].upper() + text[1:]
        if blocks and blocks[-1][0] == (name, how):
            blocks[-1][1].append(sentence)
        else:
            lead = voice.get("warn" if how == "warns" else "answer") if isinstance(voice, dict) else None
            blocks.append(((name, how), [lead, sentence] if lead else [sentence]))
    speech = "\n\n".join("《" + " ".join(parts) + "》" for _, parts in blocks)
    answering = next((name for (name, how), _ in blocks if how == "reports"), None)
    steps = ((meta.get("advisor_skills") or {}).get(answering) or {}).get("process") if answering else None
    return (f"⟐ {answering}: " + " ▸ ".join(steps) + "\n\n" + speech) if steps and isinstance(steps, list) else speech


def advisor_notices(save, state, meta, R):
    """The advisor speaks up by itself, once per thing per scene: threats, concealed things,
    quest targets that are here, and low HP."""
    adv = advisor(state, meta)
    if not adv:
        return
    sc, p = state["scene"], state["player"]
    seen = sc.setdefault("noticed", [])

    def notice(key, text):
        if key not in seen:
            seen.append(key)
            R.lines.append(f"[INSIGHT] {adv[0]} warns: {text}")
    for n in hostile_present(state):
        foe = get_foe(save, state, n, meta)
        notice("threat:" + n["name"], threat_text(meta, p, foe) + f". Escape odds: {escape_odds(p, foe)}%.")
    hidden = sum(i["hidden"] for i in sc["items"])
    if hidden:
        notice("hidden", f"something is concealed here ({hidden}). Ask for an analysis, or search.")
    for q in tracker.active(state):
        if q["location"].lower() != state["location"].lower():
            continue
        for o in q["objectives"]:
            if not o["done"] and o["type"] != "reach":
                there = tracker.find(sc["npcs"], o["target"]) or tracker.find(scene.visible_items(sc), o["target"])
                if there:
                    notice(f"quest:{q['id']}:{o['target']}", f"the target of '{q['title']}' is here: {there['name']}.")
    if p["hp"] <= p["max_hp"] * 0.3:
        notice("low_hp", f"your HP is {p['hp']}/{p['max_hp']}. Recover or retreat.")
    elif "low_hp" in seen:
        seen.remove("low_hp")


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


def finish_quests(state, progress_lines, completed, R, meta=None):
    R.lines += progress_lines
    for q in completed:
        award_xp(state["player"], q["reward_xp"], R.lines, meta)
        R.facts.append(f"Quest completed: {q['title']}.")
        tracker.remember(state, q["giver"], q.get("giver_at", ""), 2, f"you finished their job '{q['title']}'")


# ---------------------------------------------------------------- resolving an action
def resolve(save, state, action, rng, meta):
    """Apply the action to the state using dice. Returns a Result. Nothing the state does not
    support is allowed to happen: unsupported actions are refused, no time passes, no narration is written."""
    R = Result()
    p, sc = state["player"], state["scene"]
    thinker = None                          # the person this action was aimed at: they get a private thought
    for m in state["npcs"].values():
        m.pop("new", None)                  # whoever you met last turn is not meeting you for the first time now
    kind = action["kind"]
    minutes = TIME_COST.get(kind, 10)
    name = p["name"]

    def refuse(msg):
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
    defending = False                                          # a raised guard against this turn's attacks

    if kind == "look":
        R.lines.append("[LOOK] The character takes in their surroundings.")
    elif kind == "search":
        hidden = [i for i in sc["items"] if i["hidden"]]
        if not hidden:
            R.lines.append("[SEARCH] The character searches carefully and finds nothing more of note.")
        else:
            r = dice.check(rng, p, "wis" if action["stat"] not in ("int", "wis") else action["stat"],
                           meta.get("search_difficulty", "medium"), bonus)
            R.lines.append("[SEARCH] " + r["line"])
            if r["success"]:
                for i in hidden:
                    i["hidden"] = False
                names = ", ".join(i["name"] for i in hidden)
                R.lines.append(f"[RESULT] Found: {names}.")
                R.facts.append(f"{name} searched {state['location']} and found: {names}.")
            else:
                R.lines.append("[RESULT] Nothing is found.")
    elif kind == "take":
        it = tracker.find(scene.visible_items(sc), item_q)
        if not it:
            if tracker.find(p["inventory"], item_q):
                return refuse("You already have that.")
            return refuse(f"There is no '{item_q}' here to take.")
        sc["items"].remove(it)
        tracker.add_item(p["inventory"], it["name"], 1, it["desc"])
        R.lines.append(f"[TAKE] {name} picks up the {it['name']}. It is now in the inventory.")
        R.facts.append(f"{name} took the {it['name']}.")
        equip(p, meta, it["name"], R, auto=True)
        pl, done = tracker.progress(state, "obtain", it["name"])
        finish_quests(state, pl, done, R, meta)
    elif kind == "drop":
        it = tracker.find(p["inventory"], item_q)
        if not it:
            return refuse(f"You do not have '{item_q}'.")
        tracker.remove_item(p["inventory"], it["name"])
        sc["items"].append({"name": it["name"], "desc": it.get("desc", ""), "hidden": False})
        R.lines.append(f"[DROP] {name} puts down the {it['name']}.")
        R.facts.append(f"{name} dropped the {it['name']} at {state['location']}.")
    elif kind == "use":
        it = tracker.find(p["inventory"], item_q)
        if not it:
            return refuse(f"You do not have '{item_q}'.")
        heal = (it.get("effect") or {}).get("heal") or world.item_stats(meta, it["name"]).get("heal")
        if heal and p["hp"] >= p["max_hp"]:
            return refuse(f"You are already at full health; the {it['name']} would be wasted.")
        if heal:
            p["hp"] = min(p["max_hp"], p["hp"] + heal)
            tracker.remove_item(p["inventory"], it["name"])
            R.lines.append(f"[USE] {name} uses the {it['name']}. HP is now {p['hp']}/{p['max_hp']}.")
        else:
            R.lines.append(f"[USE] {name} uses the {it['name']}. It has no special mechanical effect.")
    elif kind == "talk":
        npc, shop = tracker.find(sc["npcs"], target_q), scene.shop_here(sc)
        trader = bool(shop) and (tracker.name_match(target_q, shop["name"]) or scene.has_trade(meta, target_q, ""))
        if target_q.lower() == "none" and not npc:      # words said to no one by name (Say mode): the engine picks who hears
            last = sc.get("talking_to") or ""
            npc = tracker.find_exact(sc["npcs"], last) if last else None
            trader = bool(shop) and last == f"the trader at {shop['name']}"
            if not npc and not trader:
                if len(sc["npcs"]) > 1:
                    return refuse("Say it to whom? Here: " + ", ".join(n["name"] for n in sc["npcs"])
                                  + ". Start with their name, for example: Gobta, where is the guild?")
                npc = sc["npcs"][0] if sc["npcs"] else None
        if npc:
            who = npc["name"]
        elif trader:                                    # "ask the vendor" at a market stall: someone is working it
            who = shop["name"] if any(n["name"] == shop["name"] for n in sc["npcs"]) else f"the trader at {shop['name']}"
        elif target_q.lower() == "none":
            who = None                                  # nobody is here: the words are said aloud to no one
        else:
            return refuse(f"There is no '{target_q}' here to talk to.")
        if who is None:
            R.lines.append(f"[TALK] {name} speaks aloud. No one is here to answer.")
        else:
            R.lines.append(f"[TALK] {name} speaks with {who}.")
            thinker, sc["talking_to"] = who, who
            if shop and who in (shop["name"], f"the trader at {shop['name']}"):    # binding, so they cannot deny their own stock
                R.lines.append(f"[TRADE] {who} sells exactly: "
                               + ", ".join(f"{w['name']} ({w['price']} coins)" for w in shop["wares"]) + ". Nothing else.")
            R.facts.append(f"{name} spoke with {who}.")
            tracker.remember(state, who, state["location"], 1, "you talked with them", cap=1)
            pl, done = tracker.progress(state, "talk", who)
            finish_quests(state, pl, done, R, meta)
    elif kind == "help":
        npc = tracker.find(sc["npcs"], target_q)
        if not npc:
            return refuse(f"There is no '{target_q}' here to help.")
        if npc["hostile"]:
            return refuse(f"{npc['name']} is hostile and will not accept your help.")
        R.lines.append(f"[HELP] {name} helps {npc['name']}.")
        thinker = npc["name"]
        R.facts.append(f"{name} helped {npc['name']}.")
        tracker.remember(state, npc["name"], state["location"], 1, "you helped them")
    elif kind == "attack":
        npc = tracker.find(sc["npcs"], target_q)
        if not npc:
            return refuse(f"There is no '{target_q}' here to attack.")
        foe = get_foe(save, state, npc, meta)
        thinker = npc["name"]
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
    elif kind == "travel":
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
            return refuse(f"You do not know a way to '{dest}' from here. Exits: {exits}. You can also name a known place.")
        new_loc = ex["leads_to"] if ex else card["name"]
        minutes = 30 if ex else TIME_COST["travel"]
        foes = [get_foe(save, state, n, meta) for n in hostile_present(state) if not n.get("fresh")]
        if foes:
            foe = max(foes, key=lambda f: f["power"])
            r = dice.check(rng, p, "dex", escape_difficulty(p, foe), bonus)
            R.lines.append(f"[ESCAPE] {name} tries to get away from {foe['name']}: " + r["line"])
            if not r["success"]:
                R.lines.append(f"[RESULT] {foe['name']} cuts off the escape. {name} is still here.")
                R.facts.append(f"{name} failed to escape from {foe['name']} at {state['location']}.")
                kind, minutes = "escape", 2         # not "travel": no new scene, and the hostiles strike below
        if kind == "travel":
            tracker.place(state, state["location"])["last_visit"] = state["clock"]      # you leave now
            state["location"] = new_loc
            events = absence_events(rng, state, meta, new_loc, state["clock"] + minutes, R)
            new_scene(save, state, meta, rng, new_loc, events)
            R.lines.append(f"[TRAVEL] {name} goes to {new_loc} ({minutes // 60}h {minutes % 60:02d}m).")
            R.facts.append(f"{name} traveled to {new_loc}.")
            pl, done = tracker.progress(state, "reach", new_loc)
            finish_quests(state, pl, done, R, meta)
    elif kind == "rest":
        if hostile_present(state):
            return refuse("You cannot rest while something hostile is here.")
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
    elif kind in ("buy", "sell"):
        shop = scene.shop_here(sc)
        if not shop:
            return refuse("No one here buys or sells goods.")
        if kind == "buy":
            ware = tracker.find(shop["wares"], item_q)
            if not ware:
                return refuse(f"No '{item_q}' is sold here. For sale: "
                              + ", ".join(f"{w['name']} ({w['price']} coins)" for w in shop["wares"]) + ".")
            if p["coins"] < ware["price"]:
                return refuse(f"The {ware['name']} costs {ware['price']} coins and you have {p['coins']}.")
            p["coins"] -= ware["price"]
            tracker.add_item(p["inventory"], ware["name"], 1, ware["desc"], ware.get("effect"))
            R.lines.append(f"[BUY] {name} buys the {ware['name']} from {shop['name']} for {ware['price']} coins. "
                           f"Coins left: {p['coins']}.")
            equip(p, meta, ware["name"], R, auto=True)
            R.facts.append(f"{name} bought the {ware['name']} for {ware['price']} coins at {state['location']}.")
        else:
            it = tracker.find(p["inventory"], item_q)
            if not it:
                return refuse(f"You do not have '{item_q}'.")
            ware = tracker.find_exact(shop["wares"], it["name"])     # a plain "stone" never sells as a "magic stone"
            if not ware:
                return refuse(f"No one here will buy the {it['name']}.")
            price = max(1, int(ware["price"] * SELL_RATE))
            tracker.remove_item(p["inventory"], it["name"])
            p["coins"] += price
            R.lines.append(f"[SELL] {name} sells the {it['name']} to {shop['name']} for {price} coins. "
                           f"Coins now: {p['coins']}.")
            R.facts.append(f"{name} sold the {it['name']} for {price} coins at {state['location']}.")
    elif kind == "recruit":
        cfg = meta.get("party")
        if not cfg:
            return refuse("No one can travel with you in this world.")
        npc = tracker.find(sc["npcs"], target_q)
        if not npc:
            return refuse(f"There is no '{target_q}' here.")
        if npc.get("companion"):
            return refuse(f"{npc['name']} is already traveling with you.")
        if npc["hostile"]:
            return refuse(f"{npc['name']} is hostile and will not follow you.")
        mem = state["npcs"].get(tracker.memory_key(state, npc["name"], state["location"]))
        if not mem or mem["disposition"] < cfg.get("min_disposition", 3):
            feel = tracker.FEELINGS[mem["disposition"]] if mem else "does not know you"
            return refuse(f"{npc['name']} {feel} and will not join you yet. Help them, or finish their jobs.")
        if len(state["party"]) >= cfg.get("max", 3):
            return refuse(f"Your party is full ({cfg.get('max', 3)}). Dismiss someone first.")
        npc["companion"] = True
        state["party"].append({"name": npc["name"], "desc": npc.get("desc", ""), "power": npc.get("power"),
                               "joined": state["clock"], "key": tracker.npc_key(npc["name"], state["location"])})
        tracker.remember(state, npc["name"], state["location"], 0, "joined you")
        R.lines.append(f"[PARTY] {npc['name']} joins you, and will travel and fight at {name}'s side from now on.")
        R.facts.append(f"{npc['name']} joined {name} at {state['location']}.")
        thinker = npc["name"]
    elif kind == "name":
        if not meta.get("naming"):
            return refuse("Names hold no special power in this world.")
        npc = tracker.find(sc["npcs"], target_q)
        if not npc:
            return refuse(f"There is no '{target_q}' here to name.")
        if npc["hostile"]:
            return refuse(f"{npc['name']} is hostile and will not accept a name from you.")
        if tracker.is_named(npc["name"]):
            return refuse(f"{npc['name']} already has a name. A name is almost never overwritten.")
        new = given_name(action.get("new_name"))
        if not new:
            return refuse("Say the name you give, for example: I name the goblin Gobzo.")
        taken = ({p["name"].lower()} | {c["name"].lower() for c in save.index().cards}
                 | {s["name"].lower() for s in state["subordinates"]} | {n["name"].lower() for n in sc["npcs"]})
        if new.lower() in taken:
            return refuse(f"The name {new} already belongs to someone.")
        err = name_npc(save, state, meta, npc, new, R)
        if err:
            return refuse(err)
        thinker = new
    elif kind == "be_named":
        cfg = meta.get("naming")
        if not cfg:
            return refuse("Names hold no special power in this world.")
        npc = tracker.find(sc["npcs"], target_q)
        if not npc:
            return refuse(f"There is no '{target_q}' here.")
        if npc["hostile"]:
            return refuse(f"{npc['name']} is hostile and will not name you.")
        if not tracker.is_named(npc["name"]):
            return refuse(f"{npc['name']} has no name of their own to give one with power.")
        if npc.get("subordinate"):
            return refuse(f"{npc['name']} is your subordinate; a subordinate cannot name their master.")
        if p.get("named"):
            return refuse(f"You already carry a name given by {p['named']['by']}.")
        mem = state["npcs"].get(tracker.memory_key(state, npc["name"], state["location"]))
        if not mem or mem["disposition"] < cfg.get("min_disposition", 2):
            feel = tracker.FEELINGS[mem["disposition"]] if mem else "does not know you"
            return refuse(f"{npc['name']} {feel} and will not name you yet.")
        master = get_foe(save, state, npc, meta)["power"] >= p["power"] * cfg.get("master_ratio", 2)
        p["named"] = {"by": npc["name"], "kind": "master" if master else "equal"}
        R.lines.append(f"[NAMING] {npc['name']} names {name}, " + (
            f"and the name binds {name} to them as their subordinate." if master else "as an equal."))
        grow_power(p, meta, int(p["power"] * float(cfg.get("power_mult" if master else "equal_mult", 1))), R.lines)
        tracker.remember(state, npc["name"], state["location"], 1, "gave you your name")
        R.facts.append(f"{npc['name']} named {name}" + (f"; {name} is now {npc['name']}'s subordinate." if master
                                                        else " as an equal."))
        thinker = npc["name"]
    elif kind == "dismiss":
        c = tracker.find(state["party"], target_q)
        if not c:
            return refuse(f"'{target_q}' is not traveling with you."
                          + (f" Companions: {', '.join(c['name'] for c in state['party'])}." if state["party"] else ""))
        tracker.remember(state, c["name"], state["location"], 0, "you sent them away")
        leave_party(state, c["name"])
        for s in state["subordinates"]:
            if s["name"] == c["name"]:
                s["home"] = state["location"]          # a subordinate waits where you leave them
        R.lines.append(f"[PARTY] {c['name']} parts ways with you and stays here.")
        R.facts.append(f"{c['name']} parted ways with {name} at {state['location']}.")
        thinker = c["name"]
    elif kind == "equip":
        it = tracker.find(p["inventory"], item_q)
        if not it:
            return refuse(f"You do not have '{item_q}'.")
        if not equip(p, meta, it["name"], R):
            return refuse(f"The {it['name']} is not a weapon or armor.")
    elif kind == "unequip":
        worn = [(s, g) for s in SLOTS for g in [gear(p, meta, s)] if g
                and (item_q.lower() == "none" or tracker.name_match(item_q, g[0]))]
        if not worn:
            return refuse("You have nothing like that equipped.")
        slot, (thing, _) = worn[0]
        p["equipped"].pop(slot, None)
        R.lines.append(f"[EQUIP] {name} puts away the {thing}.")
    elif kind == "defend":
        if not hostile_present(state):
            return refuse("Nothing here is attacking you.")
        defending = True
        R.lines.append(f"[DEFEND] {name} raises their guard (+{DEFEND_AC} AC against the attacks that come now).")
    elif kind == "insight":
        if not adv:
            return refuse("You have no skill that analyzes things for you. Try looking around or searching.")
        analyze(save, state, meta, adv[0], target_q, R)
    elif kind == "evolve":
        known = open_evolutions(state, meta)
        ready = [e for e in known if qualifies(state, e)]
        wanted = tracker.find(known, target_q, key="to") if target_q.lower() != "none" else None
        if wanted:                                  # one goal can have several paths (a name, or a magic stone)
            wanted = next((e for e in ready if e["to"] == wanted["to"]), wanted)
        if not ready or (wanted and wanted not in ready):
            return refuse("You do not meet the conditions to evolve."
                          + (" " + "; ".join(needs_text(e, meta) for e in known) + "." if known else ""))
        evolve(state, meta, rng, wanted or ready[0], R)
    elif kind == "quest":
        if not scene.can_offer_quest(meta, state):
            return refuse("No one here is offering work. Quests come from towns, guilds and the people in them.")
        if len(tracker.active(state)) >= config.MAX_ACTIVE_QUESTS:
            return refuse(f"You already have {config.MAX_ACTIVE_QUESTS} active quests. Finish one first.")
        q = make_quest(save, state, meta, rng)
        if not q:
            return refuse("There is no work available right now.")
        q["giver_at"] = state["location"]
        tracker.remember(state, q["giver"], state["location"], 0, f"gave you the job '{q['title']}'")
        R.lines.append(f"[QUEST] New quest: '{q['title']}' from {q['giver']}: {q['summary']} Go to {q['location']}.")
        R.facts.append(f"{name} accepted the quest '{q['title']}' from {q['giver']}.")
    else:  # check, other
        if kind == "check" or action["difficulty"] in ("very_hard", "impossible"):
            r = dice.check(rng, p, action["stat"], action["difficulty"], bonus)
            R.lines.append("[CHECK] " + r["line"])
        else:
            R.lines.append("[ACTION] A simple, harmless act. It succeeds and nothing else changes.")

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


# ---------------------------------------------------------------- narrating
def build_prompt(save, state, meta, user_input, lines, extra_pins=()):
    recent = save.recent(config.RECENT_TURNS)
    last_text = recent[-1]["narration"] if recent else ""
    index = save.index()
    p = state["player"]
    pins = (list(state.get("pins", [])) if save.turn_count() < 4 else []) + list(extra_pins)
    for t in p["techniques"]:                        # your own skills: the narrator always knows what they do
        c = index.find(t, kind="skill")
        if c and tracker.name_match(t, c["name"]):
            pins.append(c["id"])
    here = index.find(state["location"])
    if here and here["kind"] == "location":
        pins.append(here["id"])                      # so people can talk about who rules this place
    for npc in state["scene"]["npcs"]:               # and everyone present speaks in character
        c = index.find(npc["name"])
        if c and c["kind"] in ("character", "race"):
            pins.append(c["id"])
    cards = index.select(user_input, last_text, pins)
    notes = "\n".join("- " + n for n in meta.get("narrator_notes", []))
    sections = [
        "WORLD STATE:\n" + "\n".join(filter(None, [
            f"Player: {p['name']}, a {ui.kind_text(p)} (level {p['level']}), HP {p['hp']}/{p['max_hp']} ({condition(p)}), "
            f"power {ui.power_text(meta, p)}"
            + (f", {p['coins']} coins" if p.get("coins") else "") + ".",   # left out at 0 so the audit still catches conjured coins
            "Equipped: " + ", ".join(g[0] for g in (gear(p, meta, s) for s in SLOTS) if g) + "."
            if any(gear(p, meta, s) for s in SLOTS) else "",
            f"Pronouns: {p['pronouns']} (others use them when they talk about the player)." if p.get("pronouns") else "",
            "Background: " + "; ".join(f"{k}: {v}" for k, v in p.get("origin", {}).items() if v and k != "location"),
            ("Skills: " + ", ".join(p["techniques"]) + ".") if p.get("techniques") else "",
            f"Time: {ui.fmt_clock(state['clock'])}.",
            ("Dead: " + ", ".join(state["dead"]) + ".") if state["dead"] else ""])),
        "SCENE (the only things that exist here):\n" + scene.scene_text(state["scene"]),
        "PEOPLE HERE (what they remember about the player, written by the game):\n"
        + tracker.present_memory(state, state["scene"]),
        "INVENTORY:\n" + tracker.inventory_text(p["inventory"]),
        "ACTIVE QUESTS:\n" + tracker.quests_text(state),
        "STORY SO FAR (older facts, condensed):\n" + (tracker.story_digest(state, config.JOURNAL_FACTS, config.STORY_DIGEST_CHARS) or "(nothing older)"),
        "RECENT FACTS (authoritative, written by the game):\n" + tracker.facts_text(state, config.JOURNAL_FACTS),
        "CARDS (background lore only; people named here are NOT present unless SCENE lists them):\n" + (cards or "(none)"),
    ]
    essentials, note = (save.get_kv("essentials") or "").strip(), (save.get_kv("note") or "").strip()
    if essentials:                                   # the player's own lore: known, like a card, never presence
        sections.insert(-1, "PLOT ESSENTIALS (background the player wrote: lore, not presence; people named here are "
                            "NOT here unless SCENE lists them):\n" + essentials)
    facts = "\n\n".join(sections)
    style = ("STYLE REFERENCE ONLY (do not continue events from it; the facts above are what happened):\n"
             + "\n".join(ENGINE_WRITTEN.sub("", t["narration"]).strip() for t in recent)) if recent else ""
    said = player_said(user_input)
    user = (facts + "\n\n" + style
            + (f"\n\nAUTHOR'S NOTE (how the player wants the story told: style only, never a fact; it changes nothing "
               f"that happens): {note}" if note else "")
            + f"\n\nPLAYER ATTEMPT: {user_input}"
            + (f"\n\nPLAYER SAID (the game has already written this line; do not repeat it): {said}" if said else "")
            + "\n\nENGINE RESULT (binding):\n"
            + ("\n".join(lines) or "(no mechanical event)") + "\n\nNarrate only this result, in the allowed style."
            + (" This is the opening: describe the starting surroundings using only the SCENE facts, then narrate the ENGINE RESULT."
               if user_input == OPENING else ""))
    system = NARRATOR_PROMPT + ("\n\nWORLD NOTES:\n" + notes if notes else "")
    known = audit.known_words(
        facts, user_input, "\n".join(lines),
        " ".join(c["name"] + " " + " ".join(c["keywords"]) for c in index.cards))
    vocab = audit.known_words(facts, user_input, "\n".join(lines))
    audit_facts = facts + "\n\nENGINE RESULT:\n" + "\n".join(lines) + "\n\nPLAYER TEXT: " + user_input
    # canon characters who are not here (and not part of this turn's result) may be talked about, never act
    here_now = {n["name"].lower() for n in state["scene"]["npcs"]} | {p["name"].lower()}
    said = "\n".join(lines).lower()
    absent = [c["name"] for c in index.cards if c["kind"] == "character" and not c.get("deprecated")
              and c["name"].lower() not in here_now and c["name"].lower() not in said]
    return system, user, audit_facts, known, vocab, absent


def npc_thought(save, state, meta, text, story, pins, thinker):
    """One short private thought for the person this turn was aimed at. Written by the model in its own
    small call (the narrator would not keep the format), then formatted and audited by the engine.
    Returns "(Name thinks: ...)", or "" if the thought broke the rules."""
    who, feeling = thinker
    card = save.index().find(re.sub(r"^the trader at ", "", who))
    gist = card_gist(card, 1000) if card and card["kind"] in ("character", "race") else "an ordinary person of this world"
    p = state["player"]
    player = (f"{p['name']} ({p['pronouns']}), " if p.get("pronouns") else f"{p['name']}, ") + f"a {ui.kind_text(p)}, {ui.power_text(meta, p)}" + (f", skills: {', '.join(p['techniques'])}" if p["techniques"] else "")
    msgs = [{"role": "system", "content": THOUGHT_PROMPT.format(who=who, feeling=feeling, card=gist, player=player,
                                                                result=" ".join(story))},
            {"role": "user", "content": "The thought:"}]
    raw = llm.generate(msgs, max_tokens=60, label="Writing a thought").strip().strip('"“”*').strip()
    thought = (audit.sentences(raw) or [""])[0][:200].strip()
    if len(thought.split()) < 4 or thought.lower().startswith((who.lower(), "he ", "she ")):
        return ""                                      # too thin, or about themselves in the third person
    if config.AUDIT != "off":
        _, _, _, known, vocab, absent = build_prompt(save, state, meta, text, story, pins)
        if audit.check(thought, "", known | audit.known_words(gist), vocab | audit.known_words(gist), absent):
            return ""
    return f"({who[0].upper() + who[1:]} thinks: {thought})"


SAID = re.compile(r'"([^"]+)"|“([^”]+)”')


def player_said(text):
    """The player's own spoken words (the quoted parts of what they typed) as the line the engine writes into
    the story: You say, "Where is the guild?" Empty when nothing is quoted. The narrator never writes it."""
    parts = [p.strip().rstrip(",;:").strip() for m in SAID.findall(text or "") for p in m if p]
    parts = [p if p.endswith((".", "!", "?", "…")) else p + "." for p in parts if p.strip(".")]
    return f'You say, "{" ".join(parts)}"' if parts else ""


def speech(text):
    """What Say mode sends: the text as words said aloud (say "..."), unless it already is that."""
    t = text.strip()
    if not t or re.match(r'say\s+["“]', t, re.I):
        return t
    return 'say "' + t.strip('"“”').replace('"', "'") + '"'


def plain_narration(state, lines):
    out = [re.sub(r"^\[[A-Z ]+\]\s*", "", l) for l in lines
           if "d20(" not in l and not l.startswith(("[INSIGHT]", "[THOUGHT]"))]
    if any(l.startswith("[LOOK]") or l.startswith("[SCENE]") for l in lines):
        out.append(state["scene"]["summary"])
    return " ".join(out)


def narrate(save, state, meta, user_input, lines, trace=None, pins=()):
    """Returns (narration, removed_count, rejected). A draft that breaks the rules is rewritten up to
    AUDIT_RETRIES times. If it still breaks them, the bad sentences are deleted and the rest is kept.
    Only if almost nothing is left does the game fall back to plain engine text. Style problems
    (talking about the player in the third person) ask for a rewrite but never delete anything."""
    system, user, facts, known, vocab, absent = build_prompt(save, state, meta, user_input, lines, pins)
    name = state["player"]["name"]
    problems, draft = [], ""
    for _ in range(config.AUDIT_RETRIES + 1):
        u = user if not problems else (user + "\n\nYOUR LAST DRAFT BROKE THE RULES: "
                                       + "; ".join(p for _, p in problems[:4])
                                       + ". Rewrite it using only the facts above, and nothing new.")
        draft = llm.generate([{"role": "system", "content": system}, {"role": "user", "content": u}])
        problems = audit.check(draft, facts, known, vocab, absent) + audit.style_problems(draft, name)
        if trace is not None:
            trace.append({"draft": draft, "problems": [p for _, p in problems]})
        if not problems:
            return draft, 0, False
    hard = [x for x in problems if x[0] != -2]
    if not hard:
        return draft, 0, False                    # only the style problem is left: keep the draft
    cleaned = audit.scrub(draft, hard)
    judged = any(i == -1 for i, _ in hard)        # the judge layer flagged something it cannot point to
    if len(cleaned) >= 30 and not judged:
        return cleaned, len({i for i, _ in hard if i >= 0}), False
    return plain_narration(state, lines), 0, True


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
                         "narration": narration, "removed": removed, "plain_text": rejected,
                         "narrate_seconds": round(time.time() - t0, 2)})
    return True


QUESTION = re.compile(r"\?\s*$|^\W*(?:what|where|how|who|why|when|which|can|could|should|am|is|are|do|does)\b", re.I)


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
    if action["kind"] == "other" and nothing and QUESTION.search(text):
        action["kind"] = "unclear"                          # "what can i do?" gets the list of what you can do
    return action


def take_turn(save, text, rng=None):
    """One turn. `rng` is the dice: a seeded one makes the turn repeatable (the playtests pass one)."""
    state = tracker.ensure_state(save.state())
    meta = save.meta()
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
    if scene is None:
        new_scene(save, state, meta, rng or random.Random(), state["location"])
    else:
        state["scene"] = scene
    tracker.add_fact(state, f"{state['player']['name']} begins the story at {state['location']}.")
    R = Result()
    intro, opening = save.get_kv("intro"), meta.get("opening")
    if not opening:
        R.lines = ["[SCENE] " + intro]
    else:                       # the world's own words (world.json "opening"), then who you are, then the narrator
        text = opening.get("awakening") or "{intro}"
        R.lead = text.replace("{intro}", intro) if "{intro}" in text else text + "\n\n" + intro
        who = opening.get("greeter") and greeter(save, state)
        if who:
            if not tracker.find(state["scene"]["npcs"], who["name"]):
                state["scene"]["npcs"].append({"name": who["name"], "desc": who["text"][:100], "hostile": False,
                                               "power": (who.get("stats") or {}).get("power"), "fresh": True})
            R.lines = [f"[SCENE] {who['name']} notices you, a newcomer, and walks over to speak with you."]
            tracker.add_fact(state, f"{who['name']} came over to greet {state['player']['name']}, a newcomer.")
    return run_turn(save, OPENING, R, state, {"player_text": OPENING, "action": {"kind": "opening"}, "parse_seconds": 0})
