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
