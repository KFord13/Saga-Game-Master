"""Optional per-turn debug log (SGM_DEBUG=1): what you typed, how it was read, what the engine decided,
every narrator draft with its audit problems, how long each step took, and how big each prompt really
was. Paste it when tuning. The last record is always kept in memory: /debug and the playtests read it."""
import json
from datetime import datetime

from . import config, llm

_last = None


def record(rec):
    """Write one turn, with the model calls it made. Never raises: a broken log must not cost the player a turn."""
    global _last
    rec = {"ts": datetime.now().astimezone().isoformat(timespec="seconds"), **rec, "calls": llm.take_calls()}
    _last = rec
    if not config.DEBUG:
        return
    try:
        config.DEBUG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(config.DEBUG_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass


def last():
    """The most recent turn's record, or None."""
    return _last


def prompt_size(rec):
    """The biggest prompt of a turn as (tokens, context size, cut): cut is True when Ollama dropped part
    of it. Ollama does that silently when a prompt is longer than the context, and keeps only half a
    context of it (measured on Ollama 0.40: 21,000 tokens sent, 6,147 kept, the start gone). So the sign
    is far fewer tokens than the text could be: prose and card text are 3 to 5 characters a token, a cut
    prompt shows 6.4 or more. None when no call reported its size."""
    sized = [c for c in rec.get("calls", []) if c.get("prompt_tokens")]
    if not sized:
        return None
    big = max(sized, key=lambda c: c["prompt_chars"])
    return big["prompt_tokens"], big["num_ctx"], cut_off(big)


def cut_off(call):
    """True when this model call's prompt was too long and Ollama cut it (see prompt_size)."""
    return bool(call.get("prompt_tokens")) and call["prompt_chars"] / call["prompt_tokens"] > 6


def report():
    if not config.DEBUG:
        return "The debug log is off. Add  export SGM_DEBUG=1  to ~/.config/sgm/env and restart."
    if _last is None:
        return "No turn has been recorded yet."
    r = _last
    lines = [f"Last turn: {r.get('outcome')}  |  you typed: {r.get('player_text')!r}",
             f"Read as: {r.get('action', {}).get('kind')}  |  reading took {r.get('parse_seconds', 0):.1f}s, "
             f"narrating {r.get('narrate_seconds', 0):.1f}s"]
    size = prompt_size(r)
    if size:
        tokens, ctx, cut = size
        lines.append(f"Biggest prompt: {tokens:,} of {ctx:,} tokens ({100 * tokens // ctx}% of the context)"
                     + (". WARNING: it was too long and Ollama cut part of it off; lower the card budget or raise the context."
                        if cut else "."))
    if r.get("left_out"):
        lines.append("Left out of the prompt to fit the context: " + " and ".join(r["left_out"]) + ".")
    for i, a in enumerate(r.get("attempts", []), 1):
        lines.append(f"Draft {i}: " + ("passed" if not a["problems"] else "; ".join(a["problems"])))
    if r.get("removed"):
        lines.append(f"Sentences removed: {r['removed']}")
    if r.get("plain_text"):
        lines.append("Fell back to plain engine text.")
    lines.append(f"Full record: {config.DEBUG_FILE}")
    return "\n".join(lines)
