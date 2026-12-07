"""World packs: worlds/<id>/world.json (rules) + cards.json (story cards)."""
import heapq
import json
import math

from . import config


def world_dir(wid):
    return config.WORLDS_DIR / wid


def list_worlds():
    if not config.WORLDS_DIR.exists():
        return []
    return sorted(p.name for p in config.WORLDS_DIR.iterdir() if (p / "world.json").exists())


def load_world(wid):
    d = world_dir(wid)
    meta = json.loads((d / "world.json").read_text())
    cards = json.loads((d / "cards.json").read_text())
    return meta, cards


def write_cards(wid, cards):
    d = world_dir(wid)
    d.mkdir(parents=True, exist_ok=True)
    (d / "cards.json").write_text(json.dumps(cards, indent=1, ensure_ascii=False))


def append_card(wid, card):
    _, cards = load_world(wid)
    cards = [c for c in cards if c["id"] != card["id"]] + [card]
    write_cards(wid, cards)


# Equipment slots (Baldur's Gate 3 style) -> the item stat that counts there: the weapon adds to attack rolls and
# damage, everything else adds to AC. An item names its slot in world.json ("slot"); without one, an item with
# "attack" is a weapon and one with "defense" is armor (worlds made before 0.14).
SLOTS = {"weapon": "attack", "offhand": "defense", "armor": "defense", "head": "defense", "hands": "defense",
         "feet": "defense", "amulet": "defense", "ring": "defense"}
RARITIES = ["common", "uncommon", "rare", "very rare", "legendary"]


def item_stats(meta, name):
    """Weapon, armor and healing values, slot, weight (kg) and rarity for an item, from the world's price list and
    loot table (by exact name), so a dagger is the same dagger whether it was bought, looted or in a starting kit."""
    for e in (meta.get("price_list") or []) + (meta.get("loot") or []):
        if (e.get("name") or "").lower() == (name or "").lower():
            st = {k: int(e[k]) for k in ("attack", "defense") if isinstance(e.get(k), int) and e[k] > 0}
            heal = (e.get("effect") or {}).get("heal")
            if isinstance(heal, int) and heal > 0:
                st["heal"] = int(heal)
            slot = e.get("slot") if e.get("slot") in SLOTS else "weapon" if st.get("attack") else "armor" if st.get("defense") else None
            if slot and st.get(SLOTS[slot]):
                st["slot"] = slot
            if isinstance(e.get("weight"), (int, float)):
                st["weight"] = e["weight"]
            if e.get("rarity") in RARITIES:
                st["rarity"] = e["rarity"]
            return st
    return {}


def weight_of(meta, item):
    """An item's weight in kg (world data, else 1 kg each), times how many you carry."""
    return round(float(item_stats(meta, item["name"]).get("weight", 1)) * item.get("qty", 1), 2)


# ---- power scale ----
def tier_of(meta, power):
    """Worlds with a numeric power metric (like Tensura's EP) turn it into a tier on a log scale.
    Every tier gap is worth +/-5 on attack rolls and x3 / divide-by-3 on damage."""
    p = meta.get("power", {})
    if p.get("mode") != "log" or not power:
        return 0
    t = math.log(max(power, 1)) / math.log(p.get("base", 3))
    return max(0, math.floor(t + 1e-9) - p.get("offset", 0))


def rank_of(meta, power):
    p = meta.get("power", {})
    label = ""
    for floor, name in p.get("ranks", []):
        if power >= floor:
            label = name
    return label


def map_name(meta, loc):
    """loc's name on the world map (world.json `geography`), matched without case, or None."""
    return next((p for p in (meta.get("geography") or {}).get("places", {}) if p.lower() == (loc or "").lower()), None)


def travel_hours(meta, a, b):
    """Hours on the shortest route between two places on the world map, or None (off the map, or no route).
    Each route in world.json is written once and goes both ways."""
    a, b = map_name(meta, a), map_name(meta, b)
    if not a or not b:
        return None
    roads = {}
    for here, pl in meta["geography"]["places"].items():
        for there, hours in (pl.get("neighbors") or {}).items():
            roads.setdefault(here, {})[there] = hours
            roads.setdefault(there, {})[here] = hours
    best, todo = {a: 0}, [(0, a)]
    while todo:
        d, here = heapq.heappop(todo)
        if here == b:
            return d
        for there, hours in roads.get(here, {}).items():
            if d + hours < best.get(there, float("inf")):
                best[there] = d + hours
                heapq.heappush(todo, (d + hours, there))
    return None
