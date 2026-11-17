"""Growing stronger: experience, EP, evolutions, awakenings, gifts to the named, and souls."""

from .. import dice, tracker, world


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


def needs_text(e, meta, state=None):
    """What an evolution still needs. With the state, each condition says how far along the player is and
    met conditions are left out."""
    pw, p = meta.get("power", {}), (state or {}).get("player")
    have = lambda now, need, text: (None if now >= need else f"{text} (you have {now:,})") if p else text
    parts = [have(p["power"] if p else 0, e["min_power"], f"{pw.get('unit', 'power')} {e['min_power']:,}")] if e.get("min_power") else []
    if e.get("requires_item") and not (p and tracker.find_exact(p["inventory"], e["requires_item"])):
        parts.append(f"a {e['requires_item']}")
    if e.get("requires_quest"):
        n = int(e["requires_quest"])
        done = sum(q["status"] == "completed" for q in state["quests"]) if p else 0
        parts.append(have(done, n, f"{n} completed quest{'s' if n != 1 else ''}"))
    if e.get("requires_named") and not (p and (p.get("named") or {}).get("kind") == "master"):
        parts.append("a name given by someone far stronger")
    if e.get("requires_souls"):
        parts.append(have(p.get("souls", 0) if p else 0, int(e["requires_souls"]), f"{int(e['requires_souls']):,} souls"))
    if e.get("requires_feats"):
        n = int(e["requires_feats"])
        parts.append(have(p.get("feats", 0) if p else 0, n, f"{n} victor{'ies' if n != 1 else 'y'} over stronger foes"))
    parts = [x for x in parts if x]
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
        if p.get("nameless"):
            p["name"] = f"Nameless {p['race']}"    # what they are is all anyone can call them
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
