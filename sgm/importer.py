"""Convert an AI Dungeon story card export (.json) into an SGM world pack's cards.json.

What it does:
- cleans the text (tabs, bullets, stray whitespace)
- sorts cards into kinds (character, location, faction, race, skill, class, age, rule, lore)
- marks which cards are canon (checkable against the wiki) and which are game rules
- keeps character-creation cards (useForCharacterCreation) so the game can build menus from them
- drops script/UI leftovers and empty cards
- pulls Existence Value (EP) numbers out of character cards and the EP list, and the
  starting EP range per race out of the race cards and the "Racial Starting Existence Values" rule
"""
import json
import re
from collections import Counter

# lowercase AI Dungeon "type" -> (kind, canon)
KINDS = {
    "character": ("character", True), "characters": ("character", True),
    "monster": ("character", True), "monsters": ("character", True), "majin": ("character", True),
    "location": ("location", True), "dungeon floors": ("location", True),
    "faction": ("faction", True),
    "race": ("race", True),
    "evolutions": ("evolution", True), "evolution": ("evolution", True),
    "evolution chains": ("evolution", True), "human evo": ("evolution", True),
    "skill": ("skill", True), "skills": ("skill", True), "skill set": ("skill", True),
    "abilities": ("skill", True), "ultimates": ("skill", True), "manas": ("skill", True),
    "sword style": ("skill", True), "sd magic nullification": ("skill", True),
    "magic": ("skill", True),
    "class": ("class", False), "age": ("age", False),
    "rule": ("rule", False), "ranking system": ("rule", False),
    "racial starting existence values": ("rule", False), "the world voice": ("rule", False),
    "free guild rules": ("rule", False), "demon lord requirements": ("rule", False),
    "existence value": ("rule", False), "ep / existence value": ("rule", False),
    "divinity": ("rule", False), "skill legend": ("rule", False),
    "ultimate skill legend": ("rule", False), "god grade equipment": ("rule", False),
    "extra skill info": ("rule", False), "unique skill info": ("rule", False),
    "ultimate skill info": ("rule", False), "skills info": ("rule", False),
    "lore": ("lore", False),
}
DROP_TYPES = {"you start out...", "before you start..", "help", "name"}
NAME_TRIGGER_KINDS = {"character", "location", "faction", "race", "evolution"}
NO_NAME = {"none", "none/custom", "none/custom "}

EP_RE = re.compile(r"(?:\bEP\b|\bEV\b|Existence (?:Value|Points?))\s*[:=\-]?\s*([0-9][0-9,]*)", re.I)
RANGE_LINE = re.compile(r"^\s*[-•]?\s*([A-Za-z' ]+?)\s*:\s*([0-9][0-9,\s]*?)\s*,?\s*[-–]\s*([0-9][0-9,\s]*)\s*$")
RANGE_IN_TEXT = re.compile(r"Existence Value:\s*([0-9][0-9,]*)\s*[–-]\s*([0-9][0-9,]*)", re.I)
EP_LIST_LINE = re.compile(r"^\s*[-•]?\s*([^:\n]+?)\s*:\s*([0-9][0-9,]*)\s*\+?\s*$")
OLD_RE = re.compile(r"\bold\b", re.I)
COMPANION_RE = re.compile(r"^(?P<p>.+?)\s+(?:abilities|ultimates|ss)\b", re.I)


def clean(text):
    t = (text or "").replace("\u200b", "").replace("\u00a0", " ")
    t = t.replace("\t•\t", "- ").replace("•", "-").replace("\t", " ")
    t = re.sub(r"[ ]{2,}", " ", t)
    t = "\n".join(line.strip() for line in t.split("\n"))
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "card"


def to_int(s):
    d = re.sub(r"\D", "", s or "")
    return int(d) if d else None


def fix_range(lo, hi):
    """Source data has typos like '7,00,000'. If hi < lo, scale hi up and flag it."""
    flagged = False
    while hi < lo and hi > 0 and hi < lo * 1000:
        hi *= 10
        flagged = True
    return lo, hi, flagged


def import_aid(raw_cards):
    report = {"dropped": [], "unknown_types": Counter(), "range_fixes": [], "power_from_text": 0,
              "power_from_list": 0, "kinds": Counter()}
    # pass 1: rule cards we parse numbers from
    race_rules, ep_list = {}, {}
    for c in raw_cards:
        t = c.get("type", "").strip().lower()
        v = clean(c.get("value", ""))
        if t == "racial starting existence values":
            for line in v.split("\n"):
                m = RANGE_LINE.match(line)
                if m:
                    lo, hi = to_int(m.group(2)), to_int(m.group(3))
                    if lo and hi:
                        lo, hi, fixed = fix_range(lo, hi)
                        race_rules[m.group(1).strip().lower()] = [lo, hi]
                        if fixed:
                            report["range_fixes"].append(f"{m.group(1).strip()}: upper bound looked like a typo, set to {hi:,}")
        if t in ("existence value",) and c.get("title", "").strip().lower() == "ep list":
            for line in v.split("\n"):
                m = EP_LIST_LINE.match(line)
                if m and to_int(m.group(2)):
                    ep_list[m.group(1).strip().lower()] = to_int(m.group(2))

    out, used_ids = [], set()
    for c in raw_cards:
        t = c.get("type", "").strip().lower().replace("\u2026", "...")
        title = clean(c.get("title", ""))
        value = clean(c.get("value", "")) or clean(c.get("description", "")) if t in ("race", "class", "age") else clean(c.get("value", ""))
        label = f"{title or '(untitled)'} [{c.get('type', '').strip()}]"
        if t in DROP_TYPES or title.lower() in ("help", "character sheet (edit me)"):
            report["dropped"].append(label + " script/UI leftover")
            continue
        if not value:
            report["dropped"].append(label + " empty")
            continue
        if t in KINDS:
            kind, canon = KINDS[t]
        else:
            kind, canon = "lore", False
            report["unknown_types"][c.get("type", "").strip()] += 1
        keys, seen = [], set()
        for k in (c.get("keys") or "").split(","):
            k = k.strip().lower()
            if k and k not in seen:
                keys.append(k)
                seen.add(k)
        name = title or (keys[0].title() if keys else "")
        if not name:
            report["dropped"].append(label + " no name")
            continue
        if not keys and kind in NAME_TRIGGER_KINDS and name.lower() not in NO_NAME:
            keys = [name.lower()]
        if name.lower() in NO_NAME:
            canon = False
        cid = f"{kind}:{slug(name)}"
        n = 2
        while cid in used_ids:
            cid = f"{kind}:{slug(name)}-{n}"
            n += 1
        used_ids.add(cid)

        stats = {}
        if kind == "character":
            m = EP_RE.search(value)
            power = to_int(m.group(1)) if m else None
            if power:
                report["power_from_text"] += 1
            else:
                for cand in [name.lower()] + keys:
                    starts = [k for k in ep_list if k.startswith(cand + " ")]
                    if cand in ep_list:
                        power = ep_list[cand]
                    elif len(starts) == 1:
                        power = ep_list[starts[0]]
                    if power:
                        report["power_from_list"] += 1
                        break
            if power:
                stats["power"] = power
        if kind == "race":
            rng = race_rules.get(name.lower())
            if not rng:
                m = RANGE_IN_TEXT.search(value)
                if m and to_int(m.group(1)) and to_int(m.group(2)):
                    lo, hi, fixed = fix_range(to_int(m.group(1)), to_int(m.group(2)))
                    rng = [lo, hi]
            if rng:
                stats["ev_range"] = rng
        blurb = clean(c.get("description", "")).split("\n")[0][:140]
        out.append({
            "id": cid, "name": name, "kind": kind, "keywords": keys, "text": value, "blurb": blurb,
            "canon": canon, "chargen": bool(c.get("useForCharacterCreation")),
            "triggered": bool(keys), "always": False, "stats": stats or None,
            "source": "aid:Tensura RPG", "wiki_title": None, "wiki_rev": None, "verified_at": None,
            "deprecated": bool(OLD_RE.search(name)), "companion_of": None,
        })
        report["kinds"][kind] += 1
    # "Rimuru Abilities II", "Testarossa SS" have no triggers in the export. Attach them to
    # their character so they come along when that character is mentioned.
    parents = [c for c in out if c["kind"] == "character"]
    report["companions"] = 0
    for c in out:
        if c["triggered"] or c["deprecated"] or c["kind"] not in ("skill", "lore"):
            continue
        m = COMPANION_RE.match(c["name"])
        if not m:
            continue
        pre = m.group("p").strip().lower()
        parent = next((p for p in parents if p["name"].lower() == pre or pre in p["keywords"]), None)
        if parent:
            c["companion_of"] = parent["id"]
            report["companions"] += 1
    report["deprecated"] = sum(1 for c in out if c["deprecated"])
    report["unknown_types"] = dict(report["unknown_types"])
    report["kinds"] = dict(report["kinds"])
    return out, report


def run(path, wid):
    from . import world
    raw = json.loads(open(path, encoding="utf-8").read())
    if not isinstance(raw, list):
        raise SystemExit("That does not look like an AI Dungeon story card export (expected a JSON list).")
    cards, rep = import_aid(raw)
    if not (world.world_dir(wid) / "world.json").exists():
        print(f"Note: worlds/{wid}/world.json does not exist yet. Cards were written, but you still need a world.json "
              f"(see worlds/tensura/world.json for an example).")
    existing = world.world_dir(wid) / "cards.json"
    if existing.exists():
        import shutil
        from datetime import datetime
        backup = existing.with_name(f"cards.backup-{datetime.now():%Y%m%d-%H%M%S}.json")
        shutil.copy(existing, backup)
        print(f"Backed up the old cards.json to {backup.name} (any wiki corrections you accepted are in that backup).")
    world.write_cards(wid, cards)
    print(f"Imported {len(cards)} of {len(raw)} cards into worlds/{wid}/cards.json")
    print("By kind:", rep["kinds"])
    print(f"Dropped {len(rep['dropped'])}:")
    for d in rep["dropped"]:
        print("  -", d)
    if rep["unknown_types"]:
        print("Unknown card types (kept as lore):", rep["unknown_types"])
    for f in rep["range_fixes"]:
        print("Auto-fixed:", f)
    print(f"Linked {rep['companions']} ability cards to their characters; flagged {rep['deprecated']} cards marked OLD as deprecated")
    print(f"Power (EP) found: {rep['power_from_text']} from card text, {rep['power_from_list']} from the EP list")
    return cards, rep
