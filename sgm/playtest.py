"""Real-model playtests: scripted scenarios played through the real engine with seeded dice, and measured.

    uv run python -m sgm playtest [scenario ...] [--quick] [--model M] [--ctx N] [--out DIR] [--seed N]
                                  [--no-gold | --gold-only]

A scenario is a data file (playtests/NN-name.json): a character, a starting scene, the inputs to type and
what the ENGINE must have decided after each one. The checks are engine facts (refused or not, the action
kind, minutes passed, inventory, HP, who is present), never a judgment of the prose. Next to them the
harness counts what each turn cost: seconds per step, the real prompt size, rewrites, deleted sentences.

playtests/gold_actions.json is the gold set: player inputs and the action each must be read as.

A run never touches the player's saves (it plays in a throwaway folder) and never goes online. Each run
appends to playtests/reports/<date>-<model>-<ctx>.jsonl and writes the .md report again from all of it,
so the scenarios can be played in a few short runs (the laptop runs hot under load)."""
import contextlib
import io
import json
import random
import re
import statistics
import tempfile
import time
from datetime import date
from pathlib import Path

import httpx

from . import audit, chargen, config, db, debuglog, engine, llm, scene, tracker, world

DIR = config.PROJECT_DIR / "playtests"
GOLD = DIR / "gold_actions.json"
STEPS = {"Reading your action": "reading the action", "Narrating": "narrating", "Writing a thought": "an NPC's thought",
         "Building the scene": "building a scene", "Writing a quest": "writing a quest"}
THOUGHT_LINE = re.compile(r"(?m)^\(.+? thinks?: .*\)$")
CHECKS = ("outcome", "kind", "about", "minutes", "location", "hp", "has_items", "lacks_items", "present", "absent",
          "scene_same", "engine_has", "engine_lacks", "narration_has", "narration_lacks", "game_over", "quests")


# ---------------------------------------------------------------- setting a game up from data
def scenarios(names=(), quick=False, folder=None):
    """The scenario files, in order. `names` picks some by number ("6") or by a part of their file name."""
    out = []
    for path in sorted(Path(folder or DIR).glob("[0-9][0-9]-*.json")):
        if names and not any(n.zfill(2) == path.stem[:2] if n.isdigit() else n.lower() in path.stem for n in names):
            continue
        scn = json.loads(path.read_text())
        if quick and not names and not scn.get("quick"):
            continue
        out.append(dict(scn, name=path.stem))
    return out


def merge(base, extra):
    """Lay `extra` over `base`, dicts inside dicts too. A scenario uses it to adjust the world's rules
    ("meta"), for example to make a world event certain."""
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            merge(base[k], v)
        else:
            base[k] = v
    return base


@contextlib.contextmanager
def sandbox(seed):
    """Play in a throwaway save folder, offline, quietly and with a fixed model seed. The player's own
    saves, debug log and settings are never touched."""
    saved = (config.SAVE_DIR, config.ONLINE_LOOKUP, config.SEED, config.DEBUG)
    with tempfile.TemporaryDirectory(prefix="sgm-playtest-") as tmp:
        config.SAVE_DIR, config.ONLINE_LOOKUP, config.SEED, config.DEBUG = Path(tmp), False, seed, False
        try:
            yield
        finally:
            config.SAVE_DIR, config.ONLINE_LOOKUP, config.SEED, config.DEBUG = saved


def new_game(spec, slot=1, seed=1):
    """A fresh save from a scenario's "world", "meta", "character" and "start". Call it inside sandbox()."""
    meta, cards = world.load_world(spec.get("world", "tensura"))
    if not spec.get("start_quest"):
        meta.pop("start_quests", None)        # a scenario tests one thing; it asks for the start quest when it wants it
    merge(meta, spec.get("meta") or {})
    ch, start = spec.get("character") or {}, spec["start"]
    style = ch.get("style", "Fighter")
    stats = next(dict(s) for name, _, s in chargen.STYLES if name == style)
    gender = next(g for g in chargen.GENDERS if g[0].lower() == ch.get("gender", "male"))
    origin = {"class": ch.get("class", "None"), "age": ch.get("age"), "location": start["location"],
              "faction": ch.get("faction"), "skill": None}
    p = chargen.build_character(meta, "" if ch.get("nameless") else ch.get("name", "Vine"), ch.get("race", "Human"), stats, ch.get("power", 3000),
                                origin, style, gender, random.Random(seed))
    p["techniques"] += [s for s in ch.get("skills", []) if s not in p["techniques"]]
    for it in ch.get("items", []):
        tracker.add_item(p["inventory"], it["name"], it.get("qty", 1), it.get("desc", ""), it.get("effect"))
        engine.equip(p, meta, it["name"], engine.Result(), auto=True)
    p["coins"] += ch.get("coins", 0)
    p["hp"] = min(p["max_hp"], ch.get("hp", p["max_hp"]))
    picked = {("race", p["race"]), ("class", origin["class"]), ("age", origin["age"]), ("location", start["location"]),
              ("faction", origin["faction"])}
    state = {"story": meta["title"], "player": p, "location": start["location"],
             "clock": start.get("clock", meta.get("start_hour", 8) * 60), "dead": [], "foes": {}, "game_over": False,
             "pins": [c["id"] for c in cards if c["chargen"] and (c["kind"], c["name"]) in picked]}
    db.delete_slot(slot)
    save = db.Save(slot)
    save.init_new(state, chargen.intro_text(meta, p), meta, cards)
    return save


def start_scene(spec, meta):
    """The scenario's starting scene in the shape the engine keeps, or None (then the director builds it)."""
    sc = spec["start"].get("scene")
    if sc is None:
        return None
    where = spec["start"]["location"]
    out = {"location": where, "summary": sc.get("summary") or f"You are in {where}.", "features": list(sc.get("features", [])),
           "items": [{"name": i["name"].lower(), "desc": i.get("desc", ""), "hidden": bool(i.get("hidden"))}
                     for i in sc.get("items", [])],
           "npcs": [{"name": n["name"], "desc": n.get("desc", ""), "hostile": bool(n.get("hostile")),
                     "power": n.get("power"), "fresh": True} for n in sc.get("npcs", [])],
           "exits": [{"label": e["label"], "leads_to": e["leads_to"]} for e in sc.get("exits", [])]}
    if sc.get("shop"):
        out["shop"] = {"name": sc["shop"], "wares": scene.wares(meta)}
    out["ambient"] = scene.ambient(meta, out)
    return out


def fill(text, state):
    """Put the newest quest's place and target into a scripted input: "go to {quest_place}"."""
    q = (tracker.active(state) or [None])[-1]
    if q and "{" in text:
        text = text.replace("{quest_place}", q["location"]).replace("{quest_target}", q["objectives"][-1]["target"])
    return text


# ---------------------------------------------------------------- checking and measuring one turn
def failures(expect, before, after, rec):
    """What the scenario says the engine must have decided, against what it did. Returns the misses, in words."""
    a = rec.get("action") or {}
    names = lambda st, key: sorted(x.get("name", x.get("label", "")).lower() for x in (st.get("scene") or {}).get(key, []))
    held = [i["name"].lower() for i in after["player"]["inventory"]]
    here = names(after, "npcs")
    engine_text, narration = "\n".join(rec.get("engine_lines", [])), rec.get("narration") or ""
    several = lambda v: v if isinstance(v, list) else [v]
    out = []
    for key, want in expect.items():
        got = None
        if key == "outcome":
            got, ok = rec["outcome"], rec["outcome"] in several(want)
        elif key == "kind":
            got, ok = a.get("kind"), a.get("kind") in several(want)
        elif key == "about":       # who or what the action is about, wherever the director put it
            got = " | ".join(str(a.get(f, "")) for f in ("target", "item", "destination"))
            ok = want.lower() in got.lower()
        elif key == "minutes":
            got = after["clock"] - before["clock"]
            ok = got == want if isinstance(want, int) else want[0] <= got <= want[1]
        elif key == "location":
            got, ok = after["location"], after["location"].lower() == want.lower()
        elif key == "hp":
            got, ok = after["player"]["hp"], want[0] <= after["player"]["hp"] <= want[1]
        elif key in ("has_items", "lacks_items"):
            got = held
            ok = all(any(w.lower() in i for i in held) == (key == "has_items") for w in want)
        elif key in ("present", "absent"):
            got = here
            ok = all(any(w.lower() in n for n in here) == (key == "present") for w in want)
        elif key == "scene_same":   # nothing appeared and nothing vanished
            got = "changed"
            ok = all(names(before, k) == names(after, k) and (before.get("scene") or {}).get("features") ==
                     (after.get("scene") or {}).get("features") for k in ("items", "npcs", "exits")) == want
        elif key in ("engine_has", "engine_lacks"):
            got = engine_text[:200]
            ok = all((w in engine_text) == (key == "engine_has") for w in want)
        elif key in ("narration_has", "narration_lacks"):
            got = narration[:200]
            ok = all((w.lower() in narration.lower()) == (key == "narration_has") for w in want)
        elif key == "game_over":
            got, ok = after["game_over"], after["game_over"] == want
        elif key == "quests":
            got = len(tracker.active(after))
            ok = got == want
        else:
            got, ok = "?", False
            want = f"(there is no check called {key!r}; the checks are: {', '.join(CHECKS)})"
        if not ok:
            out.append(f"{key}: wanted {want!r}, got {got!r}")
    return out


def play_turn(save, name, i, text, expect, rng, opening_scene=None, opening=False):
    """Play one turn (or the opening) and return (record, before, after, debug record)."""
    before, mark, error = tracker.ensure_state(save.state()), debuglog.last(), ""
    t0 = time.time()
    with contextlib.redirect_stdout(io.StringIO()) as shown:
        try:
            if opening:
                engine.begin(save, rng, opening_scene)
            else:
                engine.take_turn(save, text, rng)
        except Exception as e:      # a harness reports a crash as a finding; it does not die of it
            error = f"{type(e).__name__}: {e}"
    wall = time.time() - t0
    rec = debuglog.last()
    if rec is mark:                 # nothing was recorded: the model failed, the character had fallen, or a crash
        rec = {"outcome": "error", "player_text": text, "action": {}, "engine_lines": [], "attempts": [],
               "calls": llm.take_calls(), "error": error or shown.getvalue().strip()[-300:]}
    after = tracker.ensure_state(save.state())
    calls, steps = rec.get("calls", []), {}
    for c in calls:
        steps[c["label"]] = round(steps.get(c["label"], 0) + c["seconds"], 2)
    narr = [c for c in calls if c["label"] == "Narrating" and c.get("prompt_tokens")]
    big = max(narr, key=lambda c: c["prompt_chars"], default=None)
    story = THOUGHT_LINE.sub("", engine.ADVISOR_TEXT.sub("", rec.get("narration") or ""))
    turn = {"type": "turn", "scenario": name, "i": i, "input": text, "outcome": rec["outcome"],
            "action": rec.get("action") or {}, "engine": rec.get("engine_lines", []), "narration": rec.get("narration") or "",
            "drafts": rec.get("attempts", []), "removed": rec.get("removed", 0), "fallback": bool(rec.get("plain_text")),
            "seconds": round(wall, 2), "steps": steps, "calls": calls,
            "prompt_tokens": big["prompt_tokens"] if big else None, "prompt_chars": big["prompt_chars"] if big else None,
            "cut": any(debuglog.cut_off(c) for c in calls),
            "no_room": any(c["prompt_tokens"] + llm.NARRATION_MAX_TOKENS > c["num_ctx"] for c in narr),
            "minutes": after["clock"] - before["clock"], "location": after["location"], "hp": after["player"]["hp"],
            "inventions": [],
            "failed": failures(expect or {}, before, after, rec), "gaps": [], "error": rec.get("error", "")}
    if rec["outcome"] == "narrated":      # what was really there this turn: for the count, and for labeling sentences later
        lines = [l for l in rec["engine_lines"] if not l.startswith(("[INSIGHT]", "[THOUGHT]"))]
        grounds = engine.build_prompt(save, after, save.meta(), text, lines)[6]
        turn["grounds"], turn["scene"] = sorted(grounds), scene.scene_text(after["scene"])
        turn["inventions"] = [list(x) for x in audit.ungrounded(story, grounds)]     # what is left after the audit
    return turn, before, after, rec


def progress_line(t):
    steps = ", ".join(f"{STEPS.get(k, k.lower())} {v:.1f}s" for k, v in t["steps"].items()) or "no model call"
    size = f", prompt {t['prompt_tokens']:,} tokens" if t["prompt_tokens"] else ""
    bad = "".join(f"\n      FAILED {f}" for f in t["failed"]) + "".join(f"\n      known gap: {f}" for f in t["gaps"])
    return f"  [{t['scenario']} #{t['i']}] {t['input'][:40]!r} -> {t['outcome']} in {t['seconds']:.1f}s ({steps}{size}){bad}"


def run_scenario(scn, seed=1, out=print):
    """Play one scenario from its start, in its own sandbox. Returns one record per turn."""
    turns = []
    with sandbox(seed):
        save = new_game(scn, 1, seed)
        try:
            def play(text, expect, gap=None, opening=False):
                dice = random.Random(f"{scn.get('seed', seed)}:{scn['name']}:{len(turns)}")   # each turn has its own dice
                got = play_turn(save, scn["name"], len(turns), text, expect, dice,
                                start_scene(scn, save.meta()) if opening else None, opening)
                if gap and got[0]["failed"]:           # a rule that is not built yet: listed, not counted
                    got[0]["gaps"], got[0]["failed"] = [f"{gap}: {f}" for f in got[0]["failed"]], []
                turns.append(got[0])
                out(progress_line(got[0]))
                return got

            play(engine.OPENING, scn["start"].get("expect"), opening=True)
            for k, step in enumerate(scn["turns"]):
                state = tracker.ensure_state(save.state())
                if state["game_over"]:
                    turns[-1]["failed"].append(f"the character fell with {len(scn['turns']) - k} step(s) still to play")
                    break
                if "wait_days" in step:      # days go by with nothing to narrate: the clock moves, no turn is played
                    state["clock"] += int(step["wait_days"] * 1440)
                    save.update_state(state)
                    continue
                reached, got = "until" not in step, None
                for _ in range(step.get("max", 1)):
                    state = tracker.ensure_state(save.state())
                    text = step.get("input")
                    if "by_goal" in step:    # what finishes the quest depends on the quest the director wrote
                        q = (tracker.active(state) or [None])[-1]
                        text = step["by_goal"].get(q["objectives"][-1]["type"]) if q else None
                    if not text or state["game_over"]:
                        break
                    got = play(fill(text, state), step.get("expect"), step.get("gap"))
                    if "until" in step and step["until"] in "\n".join(got[0]["engine"]):
                        reached = True
                        break
                if got is None:
                    turns[-1]["failed"].append(f"step {k + 1} could not be played (no quest to finish, or the character fell)")
                elif not reached:
                    got[0]["failed"].append(f"never reached {step['until']!r} in {step.get('max', 1)} tries")
                elif step.get("last"):       # checks for the end of a repeated step (the fight is over, the quest is done)
                    got[0]["failed"] += failures(step["last"], *got[1:])
        finally:
            save.close()
    return turns


# ---------------------------------------------------------------- the gold set: is the player's text read right?
def score_gold(gold, limit=None, seed=1, out=print):
    """Read every gold input with the director, exactly as a turn would. Returns one record per input."""
    recs, states = [], {}
    several = lambda v: v if isinstance(v, list) else [v]
    with sandbox(seed):
        for i, g in enumerate(gold["inputs"][:limit]):
            if g["in"] not in states:
                save = new_game(gold["contexts"][g["in"]], 2, seed)
                state = tracker.ensure_state(save.state())
                state["scene"] = start_scene(gold["contexts"][g["in"]], save.meta())
                states[g["in"]] = (state, save.meta())
                save.close()
            state, meta = states[g["in"]]
            llm.take_calls()
            t0 = time.time()
            a = engine.read_action(json.loads(json.dumps(state)), meta, g["text"])
            about = " | ".join(str(a.get(f, "")) for f in ("target", "item", "destination"))
            missed = [f for f in ("target", "item", "destination", "skill", "new_name") if f in g
                      and g[f].lower() not in str(a.get(f, "")).lower()]
            missed += ["about"] if "about" in g and not any(w.lower() in about.lower() for w in several(g["about"])) else []
            rec = {"type": "gold", "i": i, "in": g["in"], "text": g["text"], "want": several(g["kind"]), "got": a["kind"],
                   "kind_ok": a["kind"] in several(g["kind"]), "missed": missed, "seconds": round(time.time() - t0, 2),
                   "action": {k: a.get(k) for k in ("kind", "target", "item", "destination", "skill", "new_name")},
                   "calls": llm.take_calls()}
            rec["ok"] = rec["kind_ok"] and not missed
            recs.append(rec)
            out(f"  [gold #{i}] {g['text'][:44]!r} -> {a['kind']}" + ("" if rec["ok"] else
                f"   MISS (wanted {'/'.join(several(g['kind']))}" + (f", wrong {', '.join(missed)}" if missed else "") + ")"))
    return recs


# ---------------------------------------------------------------- the report
def ollama_ps():
    """How big the loaded narrator model is and how much of it runs on the GPU. Empty if Ollama does not say."""
    try:
        data = httpx.get(f"{config.OLLAMA_URL}/api/ps", timeout=5).json()
    except Exception:
        return {}
    for m in data.get("models", []):
        if config.MODEL in (m.get("name"), m.get("model")) and m.get("size"):
            return {"size_gb": round(m["size"] / 1e9, 1), "gpu_percent": round(100 * m.get("size_vram", 0) / m["size"]),
                    "context": m.get("context_length")}
    return {}


def read_records(path):
    """A run file's records. Playing a scenario (or the gold set) again replaces its earlier records."""
    recs = [json.loads(l) for l in Path(path).read_text().splitlines() if l.strip()]
    latest = {(r["type"], r.get("scenario")): r["run"] for r in recs}
    return [r for r in recs if r["run"] == latest[(r["type"], r.get("scenario"))]]


def report(recs):
    """The markdown report: headline numbers, one row per scenario, what failed, where the time went,
    the misread inputs, and five narrations to read."""
    mean = lambda xs: statistics.fmean(xs) if xs else 0.0
    run = next((r for r in reversed(recs) if r["type"] == "run"), {})
    turns = [r for r in recs if r["type"] == "turn"]
    gold = [r for r in recs if r["type"] == "gold"]
    narrated = [t for t in turns if t["outcome"] == "narrated"]
    calls = [c for t in turns for c in t["calls"]]
    narr = [c for c in calls if c["label"] == "Narrating" and c.get("prompt_tokens")]
    ctx = run.get("num_ctx") or config.NUM_CTX
    per_step = {label: [t["steps"][label] for t in turns if label in t["steps"]] for label in STEPS}
    slowest = max((l for l in per_step if per_step[l]), key=lambda l: mean(per_step[l]), default=None)
    failed = [(t, f) for t in turns for f in t["failed"]]
    gaps = [(t, f) for t in turns for f in t.get("gaps", [])]
    flagged = [t for t in narrated if t["inventions"]]
    caught = lambda key: sum(p.startswith(key) for t in narrated for d in t["drafts"] for p in d.get("problems", []))
    speeds = [c["tokens_per_second"] for c in narr if c.get("tokens_per_second")]
    ps = run.get("ollama") or {}
    model = (run.get("model") or "?").split("/")[-1]
    rows = [("Scenarios", f"{len({t['scenario'] for t in turns})} ({len(turns)} turns: {len(narrated)} narrated, "
             f"{sum(t['outcome'] == 'refused' for t in turns)} refused, {sum(t['outcome'] == 'unclear' for t in turns)} not "
             f"understood, {sum(t['outcome'] == 'error' for t in turns)} errors)"),
            ("Failed checks", f"{len(failed)}" + (f" (plus {len(gaps)} known gaps: rules that are not built yet)" if gaps else "")),
            ("Average narrated turn", f"{mean([t['seconds'] for t in narrated]):.1f} s (" + ", ".join(
                f"{STEPS[l]} {mean(per_step[l]):.1f} s" for l in STEPS if per_step[l]) + ")"),
            ("Slowest step", f"{STEPS[slowest]}: {mean(per_step[slowest]):.1f} s on average, {max(per_step[slowest]):.1f} s at worst"
             if slowest else "no model call was made"),
            ("Narrator prompt size", f"median {statistics.median(c['prompt_tokens'] for c in narr):,.0f} tokens, largest "
             f"{max(c['prompt_tokens'] for c in narr):,} of {ctx:,} ({100 * max(c['prompt_tokens'] for c in narr) // ctx}%)"
             if narr else "not reported"),
            ("Prompts cut off by Ollama", f"{sum(t['cut'] for t in turns)} turns"
             + (f"; {sum(t['no_room'] for t in turns)} turns left no room for the full reply" if any(t["no_room"] for t in turns) else "")),
            ("Narrator speed", f"{statistics.median(speeds):.0f} tokens a second" if speeds else "not reported"),
            ("Audit", f"{sum(max(0, len(t['drafts']) - 1) for t in narrated)} rewrites, {sum(t['removed'] for t in narrated)} "
             f"sentences deleted, {sum(t['fallback'] for t in narrated)} plain-text fallbacks"),
            ("Caught in drafts", ", ".join(f"{caught(key)} {what}" for key, what in (
                ("invented people or place", "invented people or places"), (audit.REPEAT, "copied old sentences"),
                ("copied the game's notes", "copied notes"), ("arrival", "unrolled arrivals")))),
            ("Invented people or places left", f"{sum(len(t['inventions']) for t in narrated)} sentences in {len(flagged)} of "
             f"{len(narrated)} narrations the player saw")]
    if gold:
        rows.append(("Reading the player's text", f"{sum(g['kind_ok'] for g in gold)} of {len(gold)} action kinds right "
                     f"({100 * sum(g['kind_ok'] for g in gold) // len(gold)}%), {sum(g['ok'] for g in gold)} fully right "
                     f"({100 * sum(g['ok'] for g in gold) // len(gold)}%), {mean([g['seconds'] for g in gold]):.1f} s each"))
    md = [f"# Playtest: {model} at {ctx:,} context ({run.get('date', date.today().isoformat())})", "",
          f"SGM {run.get('version', config.VERSION)}. Narrator `{run.get('model')}`, director `{run.get('director')}`, "
          f"temperature {run.get('temperature')}, seed {run.get('seed')}, card budget {run.get('card_budget', 0):,} characters."
          + (f" Ollama: {ps['size_gb']} GB loaded, {ps['gpu_percent']}% on the GPU." if ps else ""), "",
          "## Headline", "", "| What | Result |", "|---|---|", *(f"| {k} | {v} |" for k, v in rows), "",
          "## Scenarios", "",
          "| Scenario | Turns | Failed checks | Avg turn | Largest prompt | Rewrites | Deleted | Fallbacks | Inventions left |",
          "|---|---|---|---|---|---|---|---|---|"]
    for name in sorted({t["scenario"] for t in turns}):
        ts = [t for t in turns if t["scenario"] == name]
        sizes = [t["prompt_tokens"] for t in ts if t["prompt_tokens"]]
        md.append(f"| {name} | {len(ts)} | {sum(len(t['failed']) for t in ts)} | {mean([t['seconds'] for t in ts]):.1f} s | "
                  f"{max(sizes) if sizes else 0:,} | {sum(max(0, len(t['drafts']) - 1) for t in ts)} | "
                  f"{sum(t['removed'] for t in ts)} | {sum(t['fallback'] for t in ts)} | {sum(len(t['inventions']) for t in ts)} |")
    for title, items in (("Failed checks", failed), ("Known gaps (rules that are not built yet)", gaps)):
        if items:
            md += ["", f"## {title}", ""] + [f"- `{t['scenario']}` turn {t['i']}, `{t['input']}` ({t['outcome']}): {f}"
                                             for t, f in items]
    md += ["", "## Where the time goes", "", "| Step | Calls | Average | Worst | Average prompt | Tokens a second |", "|---|---|---|---|---|---|"]
    for label, words in STEPS.items():
        cs = [c for c in calls if c["label"] == label]
        if cs:
            pt, sp = [c["prompt_tokens"] for c in cs if c.get("prompt_tokens")], [c["tokens_per_second"] for c in cs if c.get("tokens_per_second")]
            md.append(f"| {words} | {len(cs)} | {mean([c['seconds'] for c in cs]):.1f} s | {max(c['seconds'] for c in cs):.1f} s | "
                      f"{mean(pt):,.0f} tokens | {statistics.median(sp):.0f} |" if pt and sp else
                      f"| {words} | {len(cs)} | {mean([c['seconds'] for c in cs]):.1f} s | {max(c['seconds'] for c in cs):.1f} s | not reported | not reported |")
    misses = [g for g in gold if not g["ok"]]
    if misses:
        md += ["", "## Player inputs that were read wrong (gold set)", ""]
        md += [f"- `{g['text']}` ({g['in']}): read as **{g['got']}**"
               + ("" if g["kind_ok"] else f", wanted {' or '.join(g['want'])}")
               + (f"; wrong {', '.join(g['missed'])}: {json.dumps({k: v for k, v in g['action'].items() if k != 'kind' and v not in ('none', '', None)})}"
                  if g["missed"] else "") for g in misses]
    score = lambda t: len(t["inventions"]) + t["removed"] + max(0, len(t["drafts"]) - 1) + 3 * t["fallback"]
    worst = [t for t in sorted(narrated, key=score, reverse=True) if score(t)][:3]
    clean = [t for t in narrated if not score(t)][:5 - len(worst)]
    if worst or clean:
        md += ["", "## Narrations to read", "", "Dashes in the model's text are shown as hyphens."]
    for t in worst + clean:
        notes = [f"{max(0, len(t['drafts']) - 1)} rewrite(s)" if len(t["drafts"]) > 1 else "",
                 f"{t['removed']} sentence(s) deleted" if t["removed"] else "", "fell back to plain engine text" if t["fallback"] else "",
                 "inventions left: " + "; ".join(f"“{s}” ({w})" for s, w in t["inventions"]) if t["inventions"] else ""]
        md += ["", f"### `{t['scenario']}` turn {t['i']}: `{t['input']}`" + ("" if score(t) else " (clean)"), "",
               "Engine: " + " / ".join(t["engine"][:4]), "", *("> " + l for l in t["narration"].splitlines() if l.strip())]
        md += ["", "Notes: " + ", ".join(n for n in notes if n) + "."] if any(notes) else []
        problems = [p for d in t["drafts"] for p in d["problems"]]
        md += ["", "Audit problems in the drafts: " + "; ".join(dict.fromkeys(problems)) + "."] if problems else []
    return re.sub(r"\s*[—–]\s*", " - ", "\n".join(md)) + "\n"


def run(names=(), quick=False, model=None, ctx=None, out_dir=None, seed=1, play=True, gold=True, out=print, label=None,
        director=None):
    """Play the scenarios and the gold set against the model and write the report. Returns (report path,
    number of failed checks), or (None, 1) if the model is not ready. A label goes into the file name, so a
    run after a change gets its own report instead of mixing with the one before."""
    saved = (config.MODEL, config.DIRECTOR_MODEL, config.NUM_CTX)
    try:
        if model or ctx or director:
            config.update(model=model, director=director or model, num_ctx=ctx)
        err = llm.check()
        if err:
            out(err)
            return None, 1
        slug = re.sub(r"[^a-z0-9]+", "-", config.MODEL.split("/")[-1].lower()).strip("-")
        tag = "-" + re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-") if label else ""
        path = Path(out_dir or DIR / "reports") / f"{date.today().isoformat()}-{slug}-{config.NUM_CTX}{tag}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        run_id = f"{time.strftime('%Y%m%dT%H%M%S')}.{time.time_ns() % 10 ** 9:09d}"     # no two runs share one
        with open(path, "a", encoding="utf-8") as f:
            def keep(recs):
                for r in recs:
                    f.write(json.dumps(dict(r, run=run_id), ensure_ascii=False) + "\n")
                f.flush()
            keep([{"type": "run", "date": date.today().isoformat(), "version": config.VERSION, "model": config.MODEL,
                   "director": config.DIRECTOR_MODEL + (" (on the CPU)" if config.DIRECTOR_ON_CPU and config.DIRECTOR_MODEL != config.MODEL else ""),
                   "num_ctx": config.NUM_CTX, "seed": seed,
                   "temperature": config.NARRATOR_OPTIONS["temperature"], "card_budget": config.CARD_CHAR_BUDGET,
                   "ollama": ollama_ps()}])
            for scn in scenarios(names, quick) if play else []:
                out(f"{scn['name']}: {scn.get('title', '')}")
                keep(run_scenario(scn, seed, out))
            if gold and GOLD.exists() and not names:
                out("gold set: reading the player's text")
                keep(score_gold(json.loads(GOLD.read_text()), 15 if quick else None, seed, out))
        recs = read_records(path)
        text = report(recs)
        path.with_suffix(".md").write_text(text)
        out("\n" + text.split("## Scenarios")[0].strip())
        out(f"\nReport: {path.with_suffix('.md')}")
        return path.with_suffix(".md"), sum(len(r["failed"]) for r in recs if r["type"] == "turn")
    finally:
        config.update(model=saved[0], director=saved[1], num_ctx=saved[2])
