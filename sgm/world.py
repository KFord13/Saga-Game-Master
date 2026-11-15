"""World packs: worlds/<id>/world.json (rules) + cards.json (story cards)."""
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


SLOTS = {"weapon": "attack", "armor": "defense"}    # equipment slot -> the item stat that fills it


def item_stats(meta, name):
    """Weapon, armor and healing values for an item, from the world's price list and loot table (by exact name),
    so a dagger is the same dagger whether it was bought, looted or part of a starting kit."""
    for e in (meta.get("price_list") or []) + (meta.get("loot") or []):
        if (e.get("name") or "").lower() == (name or "").lower():
            st = {k: int(e[k]) for k in ("attack", "defense") if isinstance(e.get(k), int) and e[k] > 0}
            heal = (e.get("effect") or {}).get("heal")
            return {**st, "heal": int(heal)} if isinstance(heal, int) and heal > 0 else st
    return {}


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
