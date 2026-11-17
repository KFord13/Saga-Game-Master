"""The scene: the small, written-down set of things that exist where the player is right now.

The narrator is only allowed to describe what is in the scene. The scene is generated once when
the player arrives somewhere, then stored in the save, so nothing in it can drift or be forgotten.
New people and creatures arrive only through the engine (dice encounters, quests), never because
the narrator felt like adding drama."""
import re

from . import config, llm, tracker, ui

SCENE_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "features": {"type": "array", "items": {"type": "string"}},
        "items": {"type": "array", "items": {"type": "object", "properties": {
            "name": {"type": "string"}, "desc": {"type": "string"}, "hidden": {"type": "boolean"}},
            "required": ["name", "desc", "hidden"]}},
        "npcs": {"type": "array", "items": {"type": "object", "properties": {
            "name": {"type": "string"}, "desc": {"type": "string"}, "hostile": {"type": "boolean"}},
            "required": ["name", "desc", "hostile"]}},
        "exits": {"type": "array", "items": {"type": "object", "properties": {
            "label": {"type": "string"}, "leads_to": {"type": "string"}}, "required": ["label", "leads_to"]}},
        "shop": {"type": "string"},
    },
    "required": ["summary", "features", "items", "npcs", "exits", "shop"],
}

SCENE_PROMPT = """You write the starting facts for one small scene of a text adventure. These facts are saved and are the ONLY things that will exist here, so keep them ordinary and believable for the place.
Rules:
- summary: 2 sentences, under 300 characters, what the place looks and feels like.
- features: up to 4 fixed things in the place (walls, a pool, a counter). No creatures.
- items: up to 3 loose objects. Mundane unless the place description clearly says otherwise. Do NOT add weapons, treasure or magic items unless the place description clearly says so. hidden=true for things that must be searched for. Names are short lowercase nouns.
- npcs: people or creatures present. Default is none. Anyone you add must be generic and unnamed (for example "a weary traveler"), except characters listed under MUST INCLUDE. Never invent named characters.
- exits: up to 3 ways out. label is how a player would describe it, leads_to is a short place name.
- shop: if TRADE HERE is yes, copy the name of the one feature or person from your lists who buys and sells goods (a stall, a shopkeeper). If TRADE HERE is no, "none".
- Nothing dramatic is happening. No fights, no emergencies, no events.
Reply with JSON only.

WORLD: {world}
PLACE: {location}
PLACE DESCRIPTION: {desc}
TRADE HERE: {trade}
MUST INCLUDE (named characters present): {must}
PLAYER: {player}"""

PROPER = tracker.PROPER
SHOP_FALLBACK = "a trader's stall"


def trim_sentence(text, limit):
    """Cut at the end of a sentence, never mid-word."""
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    cut = max(text.rfind(". ", 0, limit), text.rfind("! ", 0, limit), text.rfind("? ", 0, limit))
    if cut > 40:
        return text[:cut + 1]
    return text[:limit].rsplit(" ", 1)[0] + "..."


def residents(index, location, dead, rng, chance=0.5):
    """Canon characters whose card mentions this place. Each one is present with some chance
    (decided by dice, not by the model)."""
    loc = (location or "").lower()
    if not loc or loc in ("wild", "unknown"):
        return []
    out = []
    for c in index.cards:
        if c["kind"] != "character" or c["name"] in dead or c.get("deprecated"):
            continue
        if re.search(r"(?<!\w)" + re.escape(loc) + r"(?!\w)", c["text"].lower()) and rng.random() < chance:
            out.append(c)
    return out[:3]


def has_trade(meta, location, text):
    """The place card (or the place name) mentions trade: one of the world's `shop_hubs` keywords."""
    hubs = meta.get("shop_hubs") or []
    return bool(hubs) and bool(re.search(r"\b(?:" + "|".join(map(re.escape, hubs)) + r")(?:e?s)?\b",
                                         f"{location} {text}", re.I))


def wares(meta):
    """The world's price list, keeping only well-formed entries (world.json is hand-edited)."""
    return [{"name": w["name"].lower(), "desc": w.get("desc", ""), "price": w["price"],
             **({"effect": w["effect"]} if w.get("effect") else {})}
            for w in meta.get("price_list") or []
            if w.get("name") and isinstance(w.get("price"), int) and w["price"] > 0]


def ambient(meta, sc):
    """Background life for a busy place: people who are scenery, not characters ("townsfolk going about their
    day"). The engine decides it from the world's `ambient` rules and the place's name and features, once,
    and it is saved with the scene. An empty place gets none; a world without the rules gets none."""
    rules = meta.get("ambient") or {}
    blob = " ".join([sc["location"], *sc["features"], (sc.get("shop") or {}).get("name", "")])

    def has(words, text):
        return bool(words) and bool(re.search(r"\b(?:" + "|".join(map(re.escape, words)) + r")(?:e?s)?\b", text, re.I))

    if has(rules.get("empty"), sc["location"]):      # the place's NAME says nobody lives here ("Sealed Cave", "Floor 50")
        return []
    out = []
    for rule in rules.get("life", []):
        if has(rule.get("where"), blob):
            out += [text for text in rule.get("life", []) if text not in out]
    return out[:int(rules.get("max", 3))]


def build(save, state, meta, rng, location=None, seeds=()):
    """Generate and validate a scene for `location`. `seeds` are quest things the engine places."""
    location = location or state["location"]
    index = save.index()
    card = index.find(location)
    desc = card["text"][:700] if card and card["kind"] == "location" else "(no description; keep it simple and ordinary)"
    trade = has_trade(meta, location, card["text"] if card and card["kind"] == "location" else "") and bool(wares(meta))
    res = residents(index, location, state["dead"], rng)
    p = state["player"]
    msgs = [{"role": "system", "content": SCENE_PROMPT.format(
                world=meta["title"], location=location, desc=desc,
                must=", ".join(f"{c['name']} ({c['text'][:80]})" for c in res) or "(none)",
                player=f"{p['name']}, a {ui.kind_text(p)}", trade="yes" if trade else "no")},
            {"role": "user", "content": "Write the scene."}]
    raw = llm.json_chat(msgs, SCENE_SCHEMA, temperature=0.4) or {}
    allowed = {c["name"].lower() for c in res}
    scene = {"location": location, "summary": trim_sentence(raw.get("summary") or f"You are in {location}.", 360),
             "features": [str(f)[:80] for f in raw.get("features", [])][:4], "items": [], "npcs": [], "exits": []}
    for it in raw.get("items", [])[:3]:
        if it.get("name") and not tracker.find(scene["items"], it["name"]):
            scene["items"].append({"name": it["name"].lower()[:40], "desc": it.get("desc", "")[:100],
                                   "hidden": bool(it.get("hidden"))})
    for n in raw.get("npcs", [])[:2]:
        name = (n.get("name") or "").strip()
        if not name or (PROPER.search(name.replace("A ", "").replace("An ", "")) and name.lower() not in allowed):
            continue   # the model invented a named character: drop it
        scene["npcs"].append({"name": name, "desc": n.get("desc", "")[:100], "hostile": bool(n.get("hostile")),
                              "power": None})
    for c in res:   # present canon characters are placed by the engine, whatever the model wrote
        if not tracker.find(scene["npcs"], c["name"]):
            scene["npcs"].append({"name": c["name"], "desc": c["text"][:100], "hostile": False,
                                  "power": (c.get("stats") or {}).get("power")})
    for e in raw.get("exits", [])[:3]:
        if e.get("label") and e.get("leads_to"):
            scene["exits"].append({"label": e["label"][:60], "leads_to": e["leads_to"][:60]})
    for seed in seeds:   # quest targets placed by the engine
        if seed["kind"] == "npc":
            scene["npcs"].append({"name": seed["name"], "desc": seed.get("desc", ""), "hostile": seed.get("hostile", True),
                                  "power": seed.get("power")})
        else:
            scene["items"].append({"name": seed["name"].lower(), "desc": seed.get("desc", ""), "hidden": False})
    if trade:   # the model only suggests WHICH person or feature trades; whether anyone does is the engine's call
        traders = [x for x in (*(n["name"] for n in scene["npcs"] if not n["hostile"] and not tracker.is_named(n["name"])),
                               *scene["features"]) if has_trade(meta, x, "")]     # "a weary merchant", "shop fronts"
        pick = next((x for x in traders if tracker.name_match(raw.get("shop") or "", x)), traders[0] if traders else None)
        if not pick:
            scene["features"].append(SHOP_FALLBACK)
            pick = SHOP_FALLBACK
        scene["shop"] = {"name": pick, "wares": wares(meta)}
    scene["ambient"] = ambient(meta, scene)
    return scene


def shop_here(scene):
    """The trader, if it is still here (a shopkeeper can be killed or leave). None otherwise."""
    shop = (scene or {}).get("shop")
    if shop and (shop["name"] in scene["features"]
                 or any(n["name"] == shop["name"] and not n["hostile"] for n in scene["npcs"])):
        return shop
    return None


def visible_items(scene):
    return [i for i in scene["items"] if not i["hidden"]]


def scene_text(scene):
    """What the narrator and the parser are allowed to know about this place. Hidden items are left out."""
    vis = visible_items(scene)
    lines = [f"Place: {scene['location']}. {scene['summary']}"]
    lines.append("Fixed features: " + (", ".join(scene["features"]) or "none"))
    lines.append("Loose items: " + (", ".join(i["name"] + (f" ({i['desc']})" if i["desc"] else "") for i in vis) or "none"))
    lines.append("People and creatures present: " + (", ".join(
        n["name"] + (" (hostile)" if n["hostile"] else "") + (" (your companion)" if n.get("companion") else "")
        for n in scene["npcs"]) or "none"))
    if scene.get("ambient"):      # a scene saved before 0.12 has none
        lines.append("Background life (scenery only: they stay in the background, never speak to the player, never "
                     "come closer, never do anything that matters): " + ", ".join(scene["ambient"]))
    lines.append("Exits: " + (", ".join(f"{e['label']} (leads to {e['leads_to']})" for e in scene["exits"]) or "none"))
    if scene.get("changes"):
        lines.append("Changes since you were last here: " + "; ".join(scene["changes"]))
    if scene.get("mood"):
        lines.append("Mood of the people: " + scene["mood"])
    shop = shop_here(scene)
    if shop:
        lines.append(f"Trader here: {shop['name']}, selling: " + ", ".join(f"{w['name']} ({w['price']} coins)" for w in shop["wares"]))
    return "\n".join(lines)


def match_exit(scene, destination):
    for e in scene["exits"]:
        if tracker.name_match(destination, e["label"]) or tracker.name_match(destination, e["leads_to"]):
            return e
    return None


def can_offer_quest(meta, state):
    hubs = [h.lower() for h in meta.get("quest_hubs", [])]
    scene = state["scene"]
    blob = " ".join([state["location"], " ".join(scene["features"]), " ".join(n["desc"] + " " + n["name"] for n in scene["npcs"])]).lower()
    return any(h in blob for h in hubs)
