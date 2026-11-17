"""Character creation, driven by the world pack: the menus are built from the story cards
marked 'use for character creation' in the AI Dungeon export."""
import math
import random

from . import dice, ui, world

STANDARD_ARRAY = [15, 14, 13, 12, 10, 8]
GENDERS = [("Male", "he/him"), ("Female", "she/her"), ("Nonbinary", "they/them")]   # (gender, pronouns)
# Play styles in plain words. Each is the standard array in a different order, so none is stronger overall.
STYLES = [
    ("Fighter", "strong and tough: hits hard and can take a beating",
     {"str": 15, "con": 14, "dex": 13, "wis": 12, "cha": 10, "int": 8}),
    ("Scout", "quick and sharp-eyed: dodges, sneaks, escapes and spots hidden things",
     {"dex": 15, "wis": 14, "con": 13, "int": 12, "cha": 10, "str": 8}),
    ("Scholar", "clever and perceptive: magic, knowledge, noticing what others miss",
     {"int": 15, "wis": 14, "dex": 13, "con": 12, "cha": 10, "str": 8}),
    ("Diplomat", "charming and bold: talks, bargains and wins people over",
     {"cha": 15, "dex": 14, "wis": 13, "con": 12, "int": 10, "str": 8}),
]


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
        rng = (c.get("stats") or {}).get("ev_range")                  # a race: how strong you start, before any blurb
        about = c.get("blurb") or (f"starting power {rng[0]:,} to {rng[1]:,}" if rng else "")
        extra = f": {about}" if about else ""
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
    """Pick a play style (plain words), or assign the six stats yourself. Returns (stats, style name)."""
    print("\nHow do you handle trouble? This sets what you are good at; the dice use it.")
    for i, (name, blurb, _) in enumerate(STYLES):
        print(f"{i}) {name}: {blurb}")
    print(f"{len(STYLES)}) Custom: assign the six stats yourself")
    while True:
        v = input_fn("Enter the number of your choice: ").strip().lower()
        if v == "auto":                                # older answer files: the plain sorted array
            return dict(zip(dice.STATS, STANDARD_ARRAY)), "Custom"
        if v.isdigit() and int(v) < len(STYLES):
            return dict(STYLES[int(v)][2]), STYLES[int(v)][0]
        if v == str(len(STYLES)):
            return custom_stats(input_fn), "Custom"


def custom_stats(input_fn=input):
    print("\nGive each stat one of the values below (15 is best, 8 is worst), or type 'auto'.")
    for s in dice.STATS:
        print(f"  {s.upper()}  {dice.STAT_NAMES[s]}: {dice.STAT_HELP[s]}")
    pool, stats = STANDARD_ARRAY.copy(), {}
    for s in dice.STATS:
        while s not in stats:
            print(f"Remaining values: {pool}")
            v = input_fn(f"{s.upper()} ({dice.STAT_NAMES[s]}): ").strip().lower()
            if v == "auto":
                left = [x for x in dice.STATS if x not in stats]
                stats.update(zip(left, sorted(pool, reverse=True)))
                pool.clear()
                break
            if v.isdigit() and int(v) in pool:
                pool.remove(int(v))
                stats[s] = int(v)
    return stats


def pick_gender(input_fn=input):
    print("\nPick a gender.")
    for i, (g, pronouns) in enumerate(GENDERS):
        print(f"{i}) {g} ({pronouns})")
    return GENDERS[_ask_index("Enter the number of your choice: ", len(GENDERS), input_fn)]


def starting_kit(meta, origin):
    """What the character starts with (world.json `starting_kits`, keyed by class or age). An entry is an
    item, or gives "coins", a "skill" (a list means one of them at random: born with it, not chosen),
    bonus "power", or "growth" (a multiplier on the power each level-up adds; class and age multiply)."""
    kits = meta.get("starting_kits", {})
    return [i for k in ("class", "age") for i in kits.get((origin.get(k) or "").lower(), [])]


def build_character(meta, name, race, stats, power, origin, style=None, gender=None, rng=None):
    rng = rng or random.Random()
    hp = max(1, 12 + dice.mod(stats["con"]))
    kit = starting_kit(meta, origin)
    inventory = [{"name": i["name"], "qty": i.get("qty", 1), "desc": i.get("desc", "")} for i in kit
                 if "name" in i and "coins" not in i]
    coins = sum(int(i["coins"]) for i in kit if "coins" in i)      # a kit entry with "coins" fills the purse
    power += sum(int(i["power"]) for i in kit if "power" in i)
    techniques = [origin["skill"]] if origin.get("skill") else []
    for i in kit:
        if "skill" in i:
            s = rng.choice(i["skill"]) if isinstance(i["skill"], list) else i["skill"]
            if s.lower() not in {t.lower() for t in techniques}:
                techniques.append(s)
    equipped = {}
    for i in inventory:                                             # your kit's weapon is in your hand from the start
        st = world.item_stats(meta, i["name"])
        for slot, key in world.SLOTS.items():
            if st.get(key):
                equipped.setdefault(slot, i["name"])
    return {"name": name or nameless_name(race), **({"nameless": True} if not name else {}),
            "race": race, "level": 1, "xp": 0, "power": power, "coins": coins,
            "tier": world.tier_of(meta, power), "hp": hp, "max_hp": hp,
            "ac": 10 + dice.mod(stats["dex"]), "stats": stats, "style": style,
            "techniques": techniques, "inventory": inventory, "equipped": equipped, "origin": origin,
            "growth": math.prod(float(i["growth"]) for i in kit if "growth" in i),
            "gender": gender[0].lower() if gender else None, "pronouns": gender[1] if gender else None}


def nameless_name(race):
    """What the game calls someone without a name: what they are."""
    return f"Nameless {race}"


def intro_text(meta, p):
    o = p["origin"]
    parts = [(f"You have no name yet, a {ui.kind_text(p)}" if p.get("nameless") else f"You are {p['name']}, a {ui.kind_text(p)}")
             + (f", {o['class']}" if o.get("class") and o["class"].lower() != "none" else "") + "."]
    if o.get("age"):
        parts.append(f"Age: {o['age']}.")
    t = p.get("techniques") or []
    if t:
        parts.append("You possess the skill" + ("s " + ", ".join(t[:-1]) + " and " if len(t) > 1 else " ") + t[-1] + ".")
    parts.append(f"You start in {o['location']}.")
    if o.get("faction") and o["faction"].lower() != "none":
        parts.append(f"Affiliation: {o['faction']}.")
    if p["inventory"]:
        parts.append("Carrying: " + ", ".join(i["name"] for i in p["inventory"]) + ".")
    if p.get("coins"):
        parts.append(f"Purse: {p['coins']} coins.")
    bonus = sum(int(i["power"]) for i in starting_kit(meta, o) if "power" in i)
    parts.append(f"Starting power: {ui.power_text(meta, p)}"
                 + (f", including {bonus:,} for being a {o['class']}" if bonus else "") + ".")
    return " ".join(parts)


def create_character(meta, cards, input_fn=input):
    """Interactive. Returns (player, pinned_card_ids, intro_text)."""
    prologue = (meta.get("opening") or {}).get("prologue")
    if prologue:                                   # the world's framing for the questions (world.json "opening")
        print("\n" + prologue)
    print("\n=== CHARACTER CREATION ===")
    naming = bool(meta.get("naming"))
    name = input_fn("What is your name? " + ("(press Enter to begin without one: in this world, a name given by "
                                              "someone strong is power) " if naming else "")).strip()
    while not name and not naming:
        name = input_fn("What is your name? ").strip()
    gender = pick_gender(input_fn)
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
    stats, style = assign_stats(input_fn)
    origin = {k: (picks[k]["name"] if picks.get(k) else None) for k in
              ("class", "age", "location", "faction", "skill")}
    origin["location"] = origin["location"] or "Unknown"
    player = build_character(meta, name, race, stats, power, origin, style, gender)
    pins = [c["id"] for c in picks.values() if c]
    return player, pins, intro_text(meta, player)
