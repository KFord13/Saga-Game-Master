"""Everything the game keeps track of: inventory, quests and the fact journal.

All of this lives in the save's state, is changed only by engine code, and is shown to the
narrator every turn, so the story can always refer back to it and never contradict it."""
import re

ARTICLES = {"a", "an", "the", "some", "my", "your", "his", "her", "their", "this", "that", "of"}
PROPER = re.compile(r"\b[A-Z][a-z]+")


def tokens(s):
    out = []
    for w in re.findall(r"[a-z0-9]+", (s or "").lower()):
        if w in ARTICLES:
            continue
        if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.append(w)
    return out


def name_match(query, name):
    a, b = set(tokens(query)), set(tokens(name))
    return bool(a) and bool(b) and (a <= b or b <= a)


def find_exact(entries, query, key="name"):
    """The entry with exactly the same words (so "stone" never counts as "magic stone")."""
    q = tokens(query)
    return next((e for e in entries if q and tokens(e[key]) == q), None)


def find(entries, query, key="name"):
    """Find the entry whose name best matches the query (exact first, then word overlap)."""
    return find_exact(entries, query, key) or next((e for e in entries if name_match(query, e[key])), None)


def ensure_state(state):
    """Add the tracking fields to saves made by older versions."""
    state.setdefault("scene", None)
    state.setdefault("quests", [])
    state.setdefault("journal", [])
    state.setdefault("quest_counter", 0)
    state.setdefault("seeds", [])
    state.setdefault("subordinates", [])      # the people the player named
    state.setdefault("places", {})
    state.setdefault("npcs", {})
    state.setdefault("party", [])
    state["player"].setdefault("inventory", [])
    state["player"].setdefault("coins", 0)
    state["player"].setdefault("equipped", {})
    state["player"]["inventory"] = [i if isinstance(i, dict) else {"name": str(i), "qty": 1, "desc": ""}
                                    for i in state["player"]["inventory"]]
    return state


# ---------------- inventory ----------------
def add_item(inv, name, qty=1, desc="", effect=None):
    have = find(inv, name)
    if have and tokens(have["name"]) == tokens(name):
        have["qty"] += qty
    else:
        inv.append({"name": name, "qty": qty, "desc": desc, **({"effect": effect} if effect else {})})


def remove_item(inv, name, qty=1):
    have = find(inv, name)
    if not have or have["qty"] < qty:
        return None
    have["qty"] -= qty
    if have["qty"] <= 0:
        inv.remove(have)
    return have


def inventory_text(inv):
    if not inv:
        return "(empty)"
    return "\n".join(f"- {i['name']}" + (f" x{i['qty']}" if i["qty"] > 1 else "")
                     + (f": {i['desc']}" if i.get("desc") else "") for i in inv)


# ---------------- journal ----------------
def add_fact(state, text):
    state["journal"].append({"clock": state["clock"], "text": text})
    del state["journal"][:-200]


def facts_text(state, n):
    from .ui import fmt_clock
    recent = state["journal"][-n:]
    return "\n".join(f"- {fmt_clock(f['clock'])}: {f['text']}" for f in recent) or "(nothing has happened yet)"


# ---------------- quests ----------------
def active(state):
    return [q for q in state["quests"] if q["status"] == "active"]


def new_quest(state, title, giver, summary, objectives, reward_xp, location):
    state["quest_counter"] += 1
    q = {"id": state["quest_counter"], "title": title, "giver": giver, "summary": summary,
         "location": location, "reward_xp": reward_xp, "status": "active",
         "objectives": [dict(o, done=False) for o in objectives]}
    state["quests"].append(q)
    return q


def progress(state, kind, target):
    """Mark matching objectives done. 'reach' counts anywhere; kill/obtain/talk only count at
    the quest's location. Returns (lines, completed_quests)."""
    lines, completed = [], []
    here = (state["location"] or "").lower()
    for q in active(state):
        for o in q["objectives"]:
            if o["done"] or o["type"] != kind or not name_match(o["target"], target):
                continue
            if kind != "reach" and q["location"] and q["location"].lower() != here:
                continue
            o["done"] = True
            lines.append(f"[QUEST] '{q['title']}': objective done: {o['text']}")
        if all(o["done"] for o in q["objectives"]):
            q["status"] = "completed"
            completed.append(q)
            lines.append(f"[QUEST COMPLETE] '{q['title']}' (reward: {q['reward_xp']} XP)")
    return lines, completed


def quests_text(state, only_active=True):
    qs = active(state) if only_active else state["quests"]
    if not qs:
        return "(no quests)"
    out = []
    for q in qs:
        out.append(f"{q['id']}. {q['title']} [{q['status']}] from {q['giver']}: {q['summary']}")
        for o in q["objectives"]:
            out.append(f"   [{'x' if o['done'] else ' '}] {o['text']}")
    return "\n".join(out)


# ---------------- places (for the world moving on while you are away) ----------------
def place(state, name):
    return state["places"].setdefault(name, {"last_visit": None, "scars": [], "mood": ""})


# ---------------- people (what NPCs remember about the player) ----------------
FEELINGS = {-3: "hates you", -2: "is angry with you", -1: "is wary of you", 0: "is neutral toward you",
            1: "is friendly toward you", 2: "trusts you", 3: "is loyal to you"}


def is_named(name):
    """"Gobta" is a named person; "a weary merchant" is not."""
    return bool(PROPER.search(re.sub(r"^(?:A|An|The) ", "", name)))


def npc_key(name, location):
    """Named people are the same person everywhere. Generic ones ("a guard") are remembered only
    where you met them, so every town's guard is not the same guard."""
    return name if is_named(name) else f"{name} @ {location}"


def memory_key(state, name, location):
    """Where someone's memory of you is kept. A companion keeps the one from where you met them,
    wherever they are now."""
    c = next((c for c in state.get("party", []) if c["name"] == name), None)
    return c["key"] if c else npc_key(name, location)


def remember(state, name, location, change=0, note="", cap=3):
    """Fixed rules, no model: disposition moves by `change` within -3..3, and a positive change never
    lifts it above `cap` (talking alone makes acquaintances, not friends). Notes are engine-written."""
    from .ui import fmt_clock
    m = state["npcs"].setdefault(memory_key(state, name, location), {"met": state["clock"], "disposition": 0, "notes": [],
                                                           "new": True})    # cleared when the next turn starts
    d = m["disposition"]
    m["disposition"] = max(d, min(cap, d + change)) if change > 0 else max(-3, d + change)
    if note and not (m["notes"] and m["notes"][-1].endswith(": " + note)):    # no "you attacked them" x5
        m["notes"].append(f"{fmt_clock(state['clock'])}: {note}")
        del m["notes"][:-5]
    return m


def memory_text(label, m):
    from .ui import fmt_clock
    met = "is meeting you for the first time right now" if m.get("new") else f"met you {fmt_clock(m['met'])}"
    return (f"- {label}: {met}, {FEELINGS[m['disposition']]} ({m['disposition']:+d})."
            + (" " + "; ".join(m["notes"]) + "." if m["notes"] else ""))


def present_memory(state, scene):
    """What the people here remember about the player. Goes to the narrator every turn."""
    out = []
    for n in scene["npcs"]:
        m = state["npcs"].get(memory_key(state, n["name"], scene["location"]))
        out.append(memory_text(n["name"], m) if m else f"- {n['name']}: has never met you.")
    return "\n".join(out) or "(no one is here)"


def people_text(state):
    return "\n".join(memory_text(k, m) for k, m in state["npcs"].items()) or "(you have not met anyone yet)"


# ---------------- story digest ----------------
def story_digest(state, skip_last, limit):
    """Older journal facts condensed day by day, newest days kept first when space runs out.
    Built from the game's own facts, never from narration, so it cannot carry invented events."""
    older = state["journal"][:-skip_last] if skip_last else list(state["journal"])
    if not older:
        return ""
    days = []
    for f in older:
        day = f["clock"] // 1440 + 1
        text = f["text"].rstrip(".")
        if days and days[-1][0] == day:
            days[-1][1].append(text)
        else:
            days.append((day, [text]))
    lines, used = [], 0
    for day, facts in reversed(days):
        line = f"Day {day}: " + "; ".join(facts) + "."
        if used + len(line) > limit:
            lines.append("(earlier days omitted)")
            break
        lines.append(line)
        used += len(line)
    return "\n".join(reversed(lines))
