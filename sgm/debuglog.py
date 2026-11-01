"""Optional per-turn debug log (SGM_DEBUG=1): what you typed, how it was read, what the engine decided,
every narrator draft with its audit problems, and how long each step took. Paste it when tuning."""
import json
from datetime import datetime

from . import config

_last = None


def record(rec):
    """Write one turn. Never raises: a broken log must not cost the player a turn."""
    global _last
    rec = {"ts": datetime.now().astimezone().isoformat(timespec="seconds"), **rec}
    _last = rec
    if not config.DEBUG:
        return
    try:
        config.DEBUG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(config.DEBUG_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass


def report():
    if not config.DEBUG:
        return "The debug log is off. Add  export SGM_DEBUG=1  to ~/.config/sgm/env and restart."
    if _last is None:
        return "No turn has been recorded yet."
    r = _last
    lines = [f"Last turn: {r.get('outcome')}  |  you typed: {r.get('player_text')!r}",
             f"Read as: {r.get('action', {}).get('kind')}  |  reading took {r.get('parse_seconds', 0):.1f}s, "
             f"narrating {r.get('narrate_seconds', 0):.1f}s"]
    for i, a in enumerate(r.get("attempts", []), 1):
        lines.append(f"Draft {i}: " + ("passed" if not a["problems"] else "; ".join(a["problems"])))
    if r.get("removed"):
        lines.append(f"Sentences removed: {r['removed']}")
    if r.get("plain_text"):
        lines.append("Fell back to plain engine text.")
    lines.append(f"Full record: {config.DEBUG_FILE}")
    return "\n".join(lines)
