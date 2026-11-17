"""Advisor skills (a voice like Great Sage): what they know and say. The engine writes their words."""

import re

from .. import scene, tracker, ui
from .base import GENERAL, SELL_RATE, speech
from .progression import needs_text, open_evolutions, qualifies
from .combat import escape_odds, get_foe, hostile_present, verdict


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


# What a question to the advisor is about, read by the engine from the player's own words (no model call).
# The first match wins; a question about one thing ("who is Rimuru?", "the goblin") is answered about that thing.
TOPICS = [(t, re.compile(rx, re.I)) for t, rx in (
    ("evolve", r"\bevol|\bawaken|\bdemon lord\b|\b(?:get|grow|become) stronger\b|\bpower up\b"),
    ("where", r"\bwhere (?:am i|are we|is this)\b|\b(?:this|what) place\b|\bmy location\b|\bwhere i am\b"),
    ("guide", r"\bwhat (?:should|do|can|must) i\b|\bwhat now\b|\bwhere (?:should|do|can|must) i\b|\bhelp\b|\bhint|"
              r"\badvi[cs]e|\bsuggest|\bnext\b|\bwhat to do\b|\bwhat do you (?:think|recommend)\b"),
    ("self", r"\bhow strong am i\b|\bmy (?:status|stats|power|condition|skills|strength|rank|name)\b|"
             r"\babout me\b|\bmyself\b|\bwho am i\b"),
    ("analyze", r"\banaly|\bscan\b|\bapprais|\bsurround|\banything (?:hidden|here)\b|\bwhat(?:'s| is) here\b"))]
SUBJECT = re.compile(r"\b(?:who|what)(?:'s| is| are| was)\s+(?:a |an |the )?(.+?)[\s?.!]*$|\babout\s+(?:a |an |the )?(.+?)[\s?.!]*$", re.I)


def topic_of(text, adv):
    """(topic, subject) of a question to the advisor: a topic from TOPICS, or the thing asked about."""
    text = re.sub(r"\b" + re.escape(adv) + r"\b[,:]?", " ", text or "", flags=re.I).strip()
    for topic, rx in TOPICS:
        if rx.search(text):
            return topic, ""
    m = SUBJECT.search(text)
    return None, ((m.group(1) or m.group(2)).strip() if m else "")


def threat_text(meta, p, foe):
    return f"{foe['name']} has {ui.power_text(meta, foe)}, {verdict(foe['tier'] - p['tier'])}"


def analyze(save, state, meta, adv, target_q, R, raw=""):
    """What the advisor skill knows, about what was asked: a person, a thing or a name; where you are; what to do
    next; how to evolve; yourself; or everything here. Every answer comes from the engine's state or a story card,
    so it is always right; that is what makes it a cheat code and not a guess."""
    p, sc = state["player"], state["scene"]
    seen = sc.setdefault("noticed", [])
    say = lambda s: R.lines.append(f"[INSIGHT] {adv} reports: {s}")
    topic, subject = topic_of(raw, adv)
    q = target_q if target_q.lower() != "none" and not tracker.name_match(target_q, adv) else ""
    words = set(tracker.tokens(q))
    if not words or words & GENERAL or (topic and not about(q, sc["npcs"] + scene.visible_items(sc) + p["inventory"])):
        q = ""                          # "how do I evolve", "where am I": the topic, not a thing called that
    q = q or ("" if topic else subject)
    words = set(tracker.tokens(q))
    if not q and topic in ("evolve", "where", "guide", "self"):
        lines = {"evolve": lambda: evolution_report(state, meta), "where": lambda: place_report(save, state),
                 "guide": lambda: suggestions(save, state, meta), "self": lambda: self_report(state, meta)}[topic]()
        for line in lines:
            R.lines.append(f"[INSIGHT] {adv} {'suggests' if topic == 'guide' else 'reports'}: {line}")
        return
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
        ready = list(dict.fromkeys(e["to"] for e in open_evolutions(state, meta) if qualifies(state, e)))
        if ready:
            say(f"you can evolve into {' or '.join(ready)} now. Say 'evolve'.")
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
    """A story card's text, condensed to whole sentences: what the advisor knows about a name. Table-like
    cards ("Rank: F | Existence Value: ...") read as sentences."""
    text = re.sub(r"(?<![.!?:])\s*\n+\s*", ". ", card["text"].strip())          # one field per line: a sentence each
    text = re.sub(r"\s*\|\s*", ". ", text).replace("\u2014", " - ")
    return scene.trim_sentence(re.sub(r"\s+", " ", text).strip(), limit)


def evolution_report(state, meta):
    """Every evolution open to the player, each target once, with what is still missing (several routes: "or")."""
    routes = {}
    for e in open_evolutions(state, meta):
        routes.setdefault(e["to"], []).append(e)
    out = []
    for to, es in routes.items():
        if any(qualifies(state, e) for e in es):
            out.append(f"you can evolve into {to} now. Say 'evolve'.")
        else:
            out.append(f"{to} needs " + ", or ".join(needs_text(e, meta, state).split(" needs ", 1)[1] for e in es) + ".")
    return out or [f"no evolution is known for a {state['player']['race']} yet. Power, names and deeds may open one."]


def place_report(save, state):
    sc, card = state["scene"], save.index().find(state["location"])
    out = [f"you are at {state['location']}."
           + (" " + card_gist(card, 260) if card and card["kind"] == "location" else "")]
    if sc["npcs"]:
        out.append("present: " + ", ".join(n["name"] + (" (hostile)" if n["hostile"] else "") for n in sc["npcs"]) + ".")
    if sc["exits"]:
        out.append("ways out: " + ", ".join(f"{e['label']} (to {e['leads_to']})" for e in sc["exits"]) + ".")
    return out


def self_report(state, meta):
    p = state["player"]
    named = p.get("named")
    out = [f"{'you have no name yet' if p.get('nameless') else 'you are ' + p['name']}, a {ui.kind_text(p)}, "
           f"{ui.power_text(meta, p)}, HP {p['hp']}/{p['max_hp']}."]
    if named:
        out.append(f"your name was given by {named['by']}" + (", and it binds you to them." if named["kind"] == "master" else "."))
    if p["techniques"]:
        out.append("skills: " + ", ".join(p["techniques"]) + ".")
    if p.get("souls") or p.get("feats"):
        out.append(f"souls {p.get('souls', 0):,}, victories over stronger foes {p.get('feats', 0)}.")
    return out


def suggestions(save, state, meta, limit=4):
    """What the player could do next, each with the words to type: the engine's own reading of the situation
    (quests first, then evolution and naming, then the people and ways out here). Raphael says these unasked;
    /hint shows them to everyone."""
    p, sc = state["player"], state["scene"]
    here = state["location"].lower()
    out = []
    for q in tracker.active(state):
        o = next((o for o in q["objectives"] if not o["done"]), None)
        if not o:
            continue
        if o["type"] == "reach" or q["location"].lower() != here:
            out.append(f"for '{q['title']}', go to {q['location']}. Type: go to {q['location']}")
        else:
            there = tracker.find(sc["npcs"], o["target"]) or tracker.find(scene.visible_items(sc), o["target"])
            verb = {"kill": "attack", "obtain": "take", "talk": "talk to"}.get(o["type"], "look for")
            out.append(f"for '{q['title']}', {o['text'][0].lower() + o['text'][1:]}. Type: "
                       + (f"{verb} {there['name']}" if there else "search" if o["type"] == "obtain" else "look around"))
    ready = list(dict.fromkeys(e["to"] for e in open_evolutions(state, meta) if qualifies(state, e)))
    if ready:
        out.append(f"you can evolve into {' or '.join(ready)}. Type: evolve")
    if p.get("nameless") and meta.get("naming") and not p.get("named"):
        for n in sc["npcs"]:
            if n["hostile"] or n.get("subordinate") or not tracker.is_named(n["name"]):
                continue
            mem = state["npcs"].get(tracker.memory_key(state, n["name"], state["location"]))
            if mem and mem["disposition"] >= meta["naming"].get("min_disposition", 2):
                out.append(f"{n['name']} trusts you and could give you a name. Type: ask {n['name']} to name you")
            elif mem:
                out.append(f"{n['name']} could name you once they trust you more: help them or finish a job for them. "
                           f"Type: help {n['name']}")
            else:
                out.append(f"{n['name']} could name you once they trust you. Type: talk to {n['name']}")
            break
    if p["hp"] <= p["max_hp"] * 0.3 and not hostile_present(state):
        out.append("your wounds need rest. Type: rest")
    if not tracker.active(state) and scene.can_offer_quest(meta, state):
        out.append("people here hand out work. Type: ask for work")
    for n in sc["npcs"]:
        if not n["hostile"] and not state["npcs"].get(tracker.memory_key(state, n["name"], state["location"])):
            out.append(f"you have not spoken with {n['name']} yet. Type: talk to {n['name']}")
            break
    if hostile_present(state):
        out.append(f"{hostile_present(state)[0]['name']} is hostile. Type: attack {hostile_present(state)[0]['name']}, or run")
    if scene.shop_here(sc):
        out.append(f"{scene.shop_here(sc)['name']} buys and sells. Type: what do you sell?")
    if sc["exits"]:
        out.append("ways on: " + ", ".join(e["label"] for e in sc["exits"]) + f". Type: go to {sc['exits'][0]['leads_to']}")
    return out[:limit] or ["nothing presses right now. Type: look around"]


def advisor_speech(lines, meta):
    """The advisor skill's words, written by the engine from its INSIGHT lines in the world's voice
    ("Answer.", "Notice."), so they are always exactly right. The narrator never writes them."""
    blocks = []
    for line in lines:
        m = re.match(r"\[INSIGHT\] (.+?) (reports|warns|suggests): (.+)", line)
        if not m:
            continue
        name, how, text = m.groups()
        voice = (meta.get("advisor_skills") or {}).get(name) or {}
        sentence = text[0].upper() + text[1:] + ("" if text.rstrip().endswith((".", "!", "?")) else ".")
        if blocks and blocks[-1][0] == (name, how):
            blocks[-1][1].append(sentence)
        else:
            lead = voice.get({"warns": "warn", "suggests": "suggest"}.get(how, "answer")) if isinstance(voice, dict) else None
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
    for tip in suggestions(save, state, meta):          # unasked: the next step of a quest, an evolution, a name
        if (tip.startswith(("for '", "you can evolve")) or " could give you a name" in tip) and "suggest:" + tip not in seen:
            seen.append("suggest:" + tip)
            R.lines.append(f"[INSIGHT] {adv[0]} suggests: {tip}")
            break
    if p["hp"] <= p["max_hp"] * 0.3:
        notice("low_hp", f"your HP is {p['hp']}/{p['max_hp']}. Recover or retreat.")
    elif "low_hp" in seen:
        seen.remove("low_hp")
