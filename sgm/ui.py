"""Terminal output. In the plain terminal everything is printed. In the full-screen app (tui.py)
a backend takes over the pieces that need real widgets (status bar, engine panel, banner)."""
import sys

from . import world

BAR = "=" * 72
_backend = None


def set_backend(backend):
    global _backend
    _backend = backend


def status(label):
    """Say what the game is doing right now (shown next to the spinner in the app)."""
    if _backend:
        _backend.activity(label)


def progress(label, tokens, cap):
    """Live token count while the model is writing (the app shows it next to the spinner)."""
    if _backend:
        _backend.progress(label, tokens, cap)


def perf(label, seconds, tokens):
    """Report how long a model call took (shown in the app's footer)."""
    if _backend:
        _backend.perf(label, seconds, tokens)


def thought(text):
    """The game's reading of what you typed, shown before anything is decided."""
    if _backend:
        return _backend.thought(text)
    print(f"  ✧ {text}")


def out(text):
    sys.stdout.write(text)
    sys.stdout.flush()


def banner():
    try:
        import pyfiglet
        art = pyfiglet.figlet_format("SGM", font="slant")
    except Exception:
        art = "S G M\n"
    caption = "Saga GameMaster: a local, engine-driven text adventure"
    if _backend:
        return _backend.banner(art.rstrip("\n"), caption)
    print(art)
    print(caption + "\n")


def fmt_clock(minutes):
    return f"Day {minutes // 1440 + 1} {minutes % 1440 // 60:02d}:{minutes % 60:02d}"


def kind_text(p):
    """What the player is, for the model: "male Slime" (just "Slime" for characters made before genders)."""
    return f"{p['gender']} {p['race']}" if p.get("gender") else p["race"]


def power_text(meta, p):
    pw = meta.get("power", {})
    if pw.get("mode") != "log":
        return f"Tier {p['tier']}"
    rank = world.rank_of(meta, p["power"])
    return f"{pw.get('unit', 'EP')} {p['power']:,}" + (f" ({rank})" if rank else "")


def status_bar(state, meta):
    if _backend:
        return _backend.status_bar(state, meta)
    p = state["player"]
    print()
    print(BAR)
    print(f" {p['name']} | {p['race']} | Lv {p['level']} | HP {p['hp']}/{p['max_hp']} | "
          f"{power_text(meta, p)} | {p.get('coins', 0)} coins | {state['location']} | {fmt_clock(state['clock'])}")
    print(BAR)


def engine_block(lines):
    if _backend:
        return _backend.engine_block(lines)
    if lines:
        print("\n--- ENGINE ---")
        for line in lines:
            print(line)
    print(BAR)
