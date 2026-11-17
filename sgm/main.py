import json
import re
import sys
import time
from collections import Counter

from . import chargen, config, db, debuglog, dice, engine, llm, scene, tracker, ui, wiki, world

# One list of commands, used for /help and for the app's autocomplete.
COMMANDS = [
    ("/help", "", "show all commands"),
    ("/say", "TEXT", "say it, word for word (in the app, ctrl+t switches to Say mode)"),
    ("/do", "TEXT", "do it (the usual way of typing)"),
    ("/note", "[TEXT]", "Author's Note: tone, pacing, focus for the narrator (/note clear)"),
    ("/essentials", "[TEXT]", "Plot Essentials: background the narrator always knows"),
    ("/notes", "[TEXT]", "your own notebook: add a note, or read them (never sent to the model)"),
    ("/export", "", "write the whole story to a markdown file"),
    ("/hint", "", "what you could do next, with the words to type (no time passes)"),
    ("/stats", "", "your character sheet"),
    ("/inventory", "", "what you are carrying (also /inv, /i)"),
    ("/quests", "", "your quests (also /q)"),
    ("/abandon", "N", "drop quest number N"),
    ("/scene", "", "what exists where you are right now"),
    ("/journal", "", "the game's own record of what has happened"),
    ("/people", "", "everyone you have met and how they feel about you"),
    ("/cards", "[word]", "count story cards, or search them by name"),
    ("/card", "NAME", "read one story card"),
    ("/research", "NAME", "look a name up on the wiki and add it as a card"),
    ("/settings", "", "change the model, context and temperature (in the app also F2)"),
    ("/debug", "", "what happened behind the scenes last turn (SGM_DEBUG=1)"),
    ("/undo", "", "rewind the last turn"),
    ("/retry", "", "rewind and redo the last turn with new dice"),
    ("/quit", "", "back to the slot menu"),
]
HELP = "Commands:\n  (just type)        what you want to do. It is an attempt; the dice decide.\n" + "\n".join(
    f"  {(c + ' ' + a).strip():<18} {d}" for c, a, d in COMMANDS)


def new_game(slot):
    worlds = world.list_worlds()
    if not worlds:
        print(f"No worlds found in {config.WORLDS_DIR}.")
        return None
    metas = {w: world.load_world(w) for w in worlds}
    print("\nPick a world.")
    for i, w in enumerate(worlds):
        print(f"{i}) {metas[w][0]['title']}")
    pick = None
    while pick is None:
        c = input("Enter the number of your choice: ").strip()
        if c.isdigit() and int(c) < len(worlds):
            pick = worlds[int(c)]
    meta, cards = metas[pick]
    player, pins, intro = chargen.create_character(meta, cards)
    state = {"story": meta["title"], "player": player, "location": player["origin"]["location"],
             "clock": meta.get("start_hour", 8) * 60, "dead": [], "foes": {}, "game_over": False,
             "pins": pins}
    db.delete_slot(slot)
    save = db.Save(slot)
    save.init_new(state, intro, meta, cards)
    return save


def settings_text(installed=()):
    same = config.DIRECTOR_MODEL == config.MODEL
    lines = ["MODEL SETTINGS (used from the next model call on)",
             f"  narrator model  {config.MODEL}",
             f"  director model  {config.DIRECTOR_MODEL}" + ("  (same as narrator)" if same else ""),
             f"  context         {config.NUM_CTX:,} tokens",
             f"  temperature     {config.NARRATOR_OPTIONS['temperature']}"]
    if installed:
        lines += ["Installed models:"] + [f"  {i}) {m}" for i, m in enumerate(installed, 1)]
    lines.append("Change: /settings model N | director N|same | ctx N | temp X | save")
    return "\n".join(lines)


def apply_settings(out=print, **changes):
    """Change the model settings while the game runs: free the GPU memory of a model no longer used,
    and load the new one now so the next turn is not slow. Returns an error string, or None."""
    try:
        installed = llm.list_models()
    except Exception:
        installed = []
    for m in (changes.get("model"), changes.get("director")):
        if m and installed and m not in installed and f"{m}:latest" not in installed:
            return f"'{m}' is not installed. Installed: {', '.join(installed)}"
    before = (config.MODEL, config.DIRECTOR_MODEL, config.NUM_CTX)
    try:
        dropped = config.update(**changes)
    except ValueError as e:
        return str(e)
    for m in dropped:
        llm.unload(m)
    if (config.MODEL, config.DIRECTOR_MODEL, config.NUM_CTX) != before:
        for m in dict.fromkeys([config.MODEL, config.DIRECTOR_MODEL]):
            out(f"Loading {m} with {config.NUM_CTX:,} tokens of context...")
            err = llm.warm(m)
            if err:
                return err
    return None


def settings_command(arg, out=print):
    """/settings in the plain terminal: show the model settings, or change one of them."""
    key, _, val = arg.partition(" ")
    key, val = key.lower(), val.strip()
    try:
        installed = llm.list_models()
    except Exception:
        installed = []
    pick = lambda v: installed[int(v) - 1] if v.isdigit() and 0 < int(v) <= len(installed) else v
    changes = {"model": {"model": pick(val)}, "director": {"director": config.MODEL if val == "same" else pick(val)},
               "ctx": {"num_ctx": val}, "temp": {"temperature": val}}.get(key) if val else None
    if key == "save":
        out(f"Saved to {config.save_settings()}. The next start uses these settings.")
    elif changes:
        err = apply_settings(out, **changes)
        out(f"Not changed: {err}." if err else settings_text())
    else:
        out(settings_text(installed))


def show_stats(state, meta):
    p = tracker.ensure_state(state)["player"]
    f = engine.fighter(p, meta)
    print(f"\n{p['name']}, {ui.kind_text(p)}" + (f" ({p['style']})" if p.get("style") else "")
          + f", level {p['level']}  ·  XP {p['xp']}/{100 * p['level']} to the next level")
    print(f"HP {p['hp']}/{p['max_hp']} ({engine.condition(p)})  ·  Armor {f['ac']} (enemies must roll this to hit you)"
          f"  ·  Power {ui.power_text(meta, p)}  ·  Coins {p.get('coins', 0)}")
    print("What you are good at (added to your dice rolls):")
    for s in dice.STATS:
        v = p["stats"][s]
        print(f"  {dice.STAT_NAMES[s]:<10} {'█' * (v - 6)}{'░' * (9 - (v - 6))} {dice.mod(v):+d}   {dice.STAT_HELP[s]}")
    gear = [f"{g[0]} ({'+%d attack' % g[1] if slot == 'weapon' else '+%d armor' % g[1]})"
            for slot in world.SLOTS for g in [engine.gear(p, meta, slot)] if g]
    print("Equipped: " + (", ".join(gear) or "nothing (equip a weapon or armor you carry)"))
    o = {k: v for k, v in p.get("origin", {}).items() if v}
    print("Background: " + ", ".join(f"{k} {v}" for k, v in o.items()))
    print("Skills: " + (", ".join(p["techniques"]) or "none yet"))
    party = state.get("party") or []
    print("Party: " + (", ".join(c["name"] for c in party) or "traveling alone"))
    named = p.get("named")
    print(f"Souls {p.get('souls', 0):,}  ·  Feats {p.get('feats', 0)} (victories over stronger foes)"
          + (f"  ·  Named by {named['by']}" + (" as an equal" if named["kind"] == "equal" else "") if named else ""))
    subs = state.get("subordinates") or []
    print("Subordinates: " + (", ".join(f"{s['name']} ({s.get('race') or '?'}, at {s['home']})" for s in subs)
                              or "none (name someone weaker than you to make one)"))
    for e in engine.open_evolutions(state, meta):
        print(("  ready: " if engine.qualifies(state, e) else "  ") + engine.needs_text(e, meta, state))


TEXTS = {   # the player's own texts for the narrator: (title, limit in config, what it is for)
    "note": ("Author's Note", "NOTE_CHARS", "how the story is told: tone, pacing, focus. The narrator reads it "
             "every turn; it never adds facts"),
    "essentials": ("Plot Essentials", "ESSENTIALS_CHARS", "background the narrator always knows: lore, never who is here"),
}


def text_setting(save, key, arg, out=print):
    """/note and /essentials: show, set or clear one of the player's texts for the narrator. Kept with the save,
    outside the turns, so /undo leaves it alone."""
    title, limit, what = TEXTS[key][0], getattr(config, TEXTS[key][1]), TEXTS[key][2]
    if not arg:
        now = save.get_kv(key)
        out(f"{title}: {now}" if now else f"No {title} yet. /{key} TEXT sets it ({what}). /{key} clear removes it.")
    elif arg.lower() == "clear":
        save.set_kv(key, None)
        out(f"{title} removed.")
    elif len(arg) > limit:
        out(f"Not saved: that is {len(arg)} characters, and the limit is {limit}.")
    else:
        save.set_kv(key, arg)
        out(f"{title} saved. The narrator reads it from the next turn.")


def notes_command(save, state, arg, out=print):
    """/notes: the player's own notebook. Kept in the save, never sent to the model."""
    notes = json.loads(save.get_kv("notes") or "[]")
    if arg:
        notes.append(f"{ui.fmt_clock(state['clock'])}, {state['location']}: {arg}")
        save.set_kv("notes", json.dumps(notes, ensure_ascii=False))
        out(f"Noted. You have {len(notes)} note{'s' if len(notes) != 1 else ''}; the model never sees them.")
    else:
        out("\nYOUR NOTES (only you see them)\n" + ("\n".join(f"  {i}. {n}" for i, n in enumerate(notes, 1))
                                                    or "  (none yet: /notes TEXT adds one)"))


def export_story(save):
    """The whole story as a markdown file: what you typed, what the engine decided, and the narration.
    Returns the file's path (~/.local/share/sgm/exports)."""
    state, rows = save.state(), save.turns()
    p = state["player"]
    md = [f"# {p['name']}: {state['story']}", "", save.get_kv("intro") or "", "",
          f"Slot {save.slot}, {len(rows)} turns, exported {time.strftime('%Y-%m-%d %H:%M')} with SGM {config.VERSION}."]
    for i, r in enumerate(rows, 1):
        after = json.loads(r["state_after"])
        md += ["", f"## {i}. {ui.fmt_clock(after['clock'])}, {after['location']}", ""]
        if r["player_input"] != engine.OPENING:
            md += [f"> {r['player_input']}", ""]
        if r["engine_text"]:
            md += ["```", r["engine_text"], "```", ""]
        md += [r["narration"]] if r["narration"] else []
    name = re.sub(r"[^a-z0-9]+", "-", p["name"].lower()).strip("-") or "story"
    path = config.SAVE_DIR.parent / "exports" / f"slot{save.slot}-{name}-{time.strftime('%Y%m%d-%H%M%S')}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(md).rstrip() + "\n", encoding="utf-8")
    return path


def play(save):
    print("\n(type /help for commands)")
    while True:
        if save.turn_count() == 0:
            engine.begin(save)
        state = save.state()
        try:
            text = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not text:
            continue
        if text.startswith("/"):
            cmd, _, arg = text[1:].partition(" ")
            cmd, arg = cmd.lower(), arg.strip()
            if cmd == "quit":
                break
            elif cmd == "help":
                print(HELP)
            elif cmd == "stats":
                show_stats(state, save.meta())
            elif cmd in ("inventory", "inv", "i"):
                p = tracker.ensure_state(state)["player"]
                print(f"\nINVENTORY ({p['coins']} coins)\n" + tracker.inventory_text(p["inventory"]))
            elif cmd in ("quests", "q"):
                print("\nQUESTS\n" + tracker.quests_text(tracker.ensure_state(state), only_active=False))
            elif cmd == "abandon":
                st = tracker.ensure_state(state)
                q = next((q for q in tracker.active(st) if arg.isdigit() and q["id"] == int(arg)), None)
                if not q:
                    print("Usage: /abandon N (see /quests for the number)")
                else:
                    q["status"] = "abandoned"
                    st["seeds"] = [x for x in st["seeds"] if x.get("quest") != q["id"]]
                    save.update_state(st)
                    print(f"Abandoned '{q['title']}'.")
            elif cmd == "settings":
                settings_command(arg)
            elif cmd in ("say", "do"):
                if not arg:
                    print(f"Usage: /{cmd} TEXT")
                else:
                    engine.take_turn(save, engine.speech(arg) if cmd == "say" else arg)
            elif cmd in TEXTS:
                text_setting(save, cmd, arg)
            elif cmd == "notes":
                notes_command(save, tracker.ensure_state(state), arg)
            elif cmd == "export":
                print(f"The story is written to {export_story(save)}")
            elif cmd == "debug":
                print(debuglog.report())
            elif cmd in ("hint", "hints"):
                st = tracker.ensure_state(state)
                print("\nHINTS\n" + ("\n".join("- " + t[0].upper() + t[1:] for t in engine.suggestions(save, st, save.meta()))
                                     if st["scene"] else "- Take any action to begin."))
            elif cmd == "scene":
                st = tracker.ensure_state(state)
                print("\n" + (scene.scene_text(st["scene"]) if st["scene"] else "No scene yet. Take any action."))
            elif cmd == "people":
                print("\nPEOPLE YOU HAVE MET\n" + tracker.people_text(tracker.ensure_state(state)))
            elif cmd == "journal":
                print("\n" + tracker.facts_text(tracker.ensure_state(state), 20))
            elif cmd == "cards":
                cards = save.cards()
                if arg:
                    hits = [c for c in cards if arg.lower() in c["name"].lower()][:40]
                    for c in hits:
                        print(f"  {c['name']} ({c['kind']})")
                    print(f"{len(hits)} shown" if hits else "No cards match.")
                else:
                    print(f"{len(cards)} cards:", dict(Counter(c["kind"] for c in cards)))
                    print("Use /cards WORD to search, /card NAME to read one.")
            elif cmd == "card":
                match = save.index().find(arg)
                print(f"{match['name']} ({match['kind']}): {match['text']}" if match else "No such card.")
            elif cmd == "research":
                if arg:
                    wiki.research(save, arg, interactive=True)
                else:
                    print("Usage: /research NAME")
            elif cmd in ("undo", "retry"):
                last = save.undo()
                if last is None:
                    print("Nothing to undo.")
                elif cmd == "undo":
                    print(f"Undid: {last}")
                    if save.turn_count():
                        ui.status_bar(save.state(), save.meta())
                elif last != engine.OPENING:
                    engine.take_turn(save, last)
            else:
                print("Unknown command. Type /help.")
            continue
        if state["game_over"]:
            print(f"{state['player']['name']} has fallen. Use /undo to rewind, or /quit.")
            continue
        engine.take_turn(save, text)


def run_save(save):
    """Play a save, and close its database file when you go back to the slot menu."""
    if save:
        try:
            play(save)
        finally:
            save.close()


def pick_slot():
    print("\nSAVE SLOTS")
    for n in range(1, config.SLOTS + 1):
        print(f"  {n}) {db.slot_summary(n) or '(empty)'}")
    print("  q) quit")
    while True:
        c = input("Choose a slot: ").strip().lower()
        if c == "q":
            return None
        if c.isdigit() and 1 <= int(c) <= config.SLOTS:
            return int(c)


def main():
    ui.banner()
    err = llm.check()
    if err:
        print(err)
        sys.exit(1)
    while True:
        slot = pick_slot()
        if slot is None:
            break
        if db.slot_summary(slot) is None:
            run_save(new_game(slot))
            continue
        choice = input("[L]oad, [N]ew game (erases this slot), [D]elete, [B]ack: ").strip().lower()
        if choice == "l":
            run_save(db.Save(slot))
        elif choice == "n":
            if input("This erases the slot. Type YES to confirm: ").strip() == "YES":
                run_save(new_game(slot))
        elif choice == "d":
            if input("Type YES to delete this save: ").strip() == "YES":
                db.delete_slot(slot)
