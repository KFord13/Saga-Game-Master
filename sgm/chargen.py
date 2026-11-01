"""Character creation, driven by the world pack: the menus are built from the story cards
marked 'use for character creation' in the AI Dungeon export."""
import math

from . import dice, ui, world

STANDARD_ARRAY = [15, 14, 13, 12, 10, 8]


def options(cards, kind):
    seen, out = set(), []
    for c in cards:
        if c["kind"] == kind and c["chargen"] and c["name"].lower() not in seen:
            seen.add(c["name"].lower())
            out.append(c)
    return out


def _ask_index(prompt, n, input_fn, allow_blank=False):
    while True:
        v = input_fn(prompt).strip()
        if allow_blank and not v:
            return None
        if v.isdigit() and int(v) < n:
            return int(v)


def pick_from(label, opts, input_fn=input, optional=False, search=False):
    print(f"\n{label}.")
    if search:
        print("Type part of a name to search, or press Enter to skip.")
        while True:
            q = input_fn("Search: ").strip().lower()
            if not q:
                return None
            hits = [c for c in opts if q in c["name"].lower()][:15]
            if not hits:
                print("No matches.")
                continue
            for i, c in enumerate(hits):
                print(f"{i}) {c['name']}")
            i = _ask_index("Enter the number of your choice (Enter to search again): ", len(hits), input_fn, True)
            if i is not None:
                return hits[i]
    for i, c in enumerate(opts):
        extra = f": {c['blurb']}" if c.get("blurb") else ""
        print(f"{i}) {c['name']}{extra}")
    if optional:
        print("Enter) skip")
    i = _ask_index("Enter the number of your choice: ", len(opts), input_fn, optional)
    return opts[i] if i is not None else None


def pick_power(meta, race_card, input_fn=input):
    pw = meta.get("power", {})
    unit = pw.get("unit", "EP")
    rng = (race_card or {}).get("stats") and race_card["stats"].get("ev_range")
    if rng:
        lo, hi = rng
        default = int(round(math.sqrt(lo * hi), -2)) if lo * hi > 10000 else int(math.sqrt(lo * hi))
        default = min(max(default, lo), hi)
        prompt = f"Starting {unit} between {lo:,} and {hi:,} (Enter for {default:,}): "
    else:
        lo, hi = 1, 10 ** 12
        default = pw.get("min_start", 1000)
        prompt = f"Starting {unit} (your race has no preset range; Enter for {default:,}): "
    while True:
        v = input_fn(prompt).strip().replace(",", "")
        if not v:
            return default
        if v.isdigit() and lo <= int(v) <= hi:
            return int(v)
        print(f"Pick a number between {lo:,} and {hi:,}.")


def assign_stats(input_fn=input):
    print("\nAssign the standard array to your D&D stats (each value used once).")
    print("These drive dice rolls. Type a value for each stat, or 'auto' to assign them for you.")
    pool, stats = STANDARD_ARRAY.copy(), {}
    for s in dice.STATS:
        while s not in stats:
            print(f"Remaining values: {pool}")
            v = input_fn(f"{s.upper()}: ").strip().lower()
            if v == "auto":
                left = [x for x in dice.STATS if x not in stats]
                stats.update(zip(left, sorted(pool, reverse=True)))
                pool.clear()
                break
            if v.isdigit() and int(v) in pool:
                pool.remove(int(v))
                stats[s] = int(v)
    return stats


def build_character(meta, name, race, stats, power, origin):
    hp = max(1, 12 + dice.mod(stats["con"]))
    kit = meta.get("starting_kits", {}).get((origin.get("class") or "").lower(), [])
    inventory = [{"name": i["name"], "qty": i.get("qty", 1), "desc": i.get("desc", "")} for i in kit if "coins" not in i]
    coins = sum(int(i["coins"]) for i in kit if "coins" in i)      # a kit entry with "coins" fills the purse
    return {"name": name, "race": race, "level": 1, "xp": 0, "power": power, "coins": coins,
            "tier": world.tier_of(meta, power), "hp": hp, "max_hp": hp,
            "ac": 10 + dice.mod(stats["dex"]), "stats": stats,
            "techniques": [origin["skill"]] if origin.get("skill") else [], "inventory": inventory,
            "origin": origin}


def intro_text(meta, p):
    o = p["origin"]
    parts = [f"The story begins. You are {p['name']}, a {o.get('age') or 'young'} {p['race']}"
             + (f" with the class {o['class']}" if o.get("class") and o["class"].lower() != "none" else "")
             + f". You start in {o['location']}."]
    if o.get("faction") and o["faction"].lower() != "none":
        parts.append(f"Affiliation: {o['faction']}.")
    if o.get("skill"):
        parts.append(f"Starting skill: {o['skill']}.")
    if p["inventory"]:
        parts.append("Carrying: " + ", ".join(i["name"] for i in p["inventory"]) + ".")
    if p.get("coins"):
        parts.append(f"Purse: {p['coins']} coins.")
    parts.append(f"Starting power: {ui.power_text(meta, p)}.")
    return " ".join(parts)


def create_character(meta, cards, input_fn=input):
    """Interactive. Returns (player, pinned_card_ids, intro_text)."""
    print("\n=== CHARACTER CREATION ===")
    name = ""
    while not name:
        name = input_fn("What is your name? ").strip()
    picks = {}
    for step in meta["chargen"]:
        opts = options(cards, step["type"])
        if not opts:
            continue
        picks[step["key"]] = pick_from(step["label"], opts, input_fn, step.get("optional", False),
                                       step.get("search", False))
    race_card = picks.get("race")
    race = race_card["name"] if race_card else "Unknown"
    power = pick_power(meta, race_card, input_fn)
    stats = assign_stats(input_fn)
    origin = {k: (picks[k]["name"] if picks.get(k) else None) for k in
              ("class", "age", "location", "faction", "skill")}
    origin["location"] = origin["location"] or "Unknown"
    player = build_character(meta, name, race, stats, power, origin)
    pins = [c["id"] for c in picks.values() if c]
    return player, pins, intro_text(meta, player)
