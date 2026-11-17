"""Thin wrapper around Ollama's HTTP API.

Every call streams, so the game can (1) stop reading the moment a JSON answer is complete instead of
waiting for a model that keeps rambling after it, (2) enforce a token cap and a time limit, and
(3) report how long each call took and how many tokens per second the model managed."""
import contextlib
import json
import os
import time

import httpx

from . import config, ui

JSON_MAX_TOKENS = int(os.environ.get("SGM_JSON_MAX_TOKENS", "700"))
NARRATION_MAX_TOKENS = int(os.environ.get("SGM_NARRATION_MAX_TOKENS", "450"))
CALL_DEADLINE = float(os.environ.get("SGM_CALL_DEADLINE", "150"))     # seconds for any single call
CALL_LOG = os.environ.get("SGM_DEBUG", "0") == "1"

_think_rejected = set()   # models that returned an error when told think=false
_calls = []               # every model call since take_calls(): what the debug log and the playtests measure


def take_calls():
    """The model calls made since this was last asked, oldest first. The list starts again."""
    out = list(_calls)
    _calls.clear()
    return out


def _payload(messages, stream, fmt=None, temperature=0.8, model=None, narrator=False, num_predict=None):
    model = model or config.MODEL
    options = {"num_ctx": config.NUM_CTX, "temperature": temperature}
    if narrator:
        options.update(config.NARRATOR_OPTIONS)
    if num_predict:
        options["num_predict"] = num_predict
    if config.DIRECTOR_ON_CPU and model == config.DIRECTOR_MODEL != config.MODEL:
        options["num_gpu"] = 0                 # no layers on the GPU: the narrator keeps the VRAM to itself
    if config.SEED is not None:
        options["seed"] = config.SEED          # the same prompt gives the same answer (playtests)
    p = {"model": model, "messages": messages, "stream": stream, "options": options,
         "keep_alive": config.KEEP_ALIVE}
    if fmt is not None:
        p["format"] = fmt
    if config.DISABLE_THINK and model not in _think_rejected:
        p["think"] = False
    return p


def _chunks(payload):
    """Yield Ollama's streamed answer, one decoded chunk at a time."""
    with httpx.stream("POST", f"{config.OLLAMA_URL}/api/chat", json=payload,
                      timeout=httpx.Timeout(CALL_DEADLINE, connect=10)) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if line:
                yield json.loads(line)


def _label_for(schema):
    props = schema.get("properties", {})
    for key, label in (("features", "Building the scene"), ("goal_type", "Writing a quest"),
                       ("violations", "Checking the narration"), ("verdict", "Fact-checking a card"),
                       ("keywords", "Writing a lore card"), ("destination", "Reading your action")):
        if key in props:
            return label
    return "Thinking"


def _record(label, model, t0, tokens, ok=True, done=None, messages=()):
    """Note one finished call. `done` is Ollama's last chunk: it says how many tokens the prompt really
    was (prompt_eval_count), which is the only way to see a prompt that was too long and got cut."""
    secs = time.time() - t0
    done = done or {}
    writing = (done.get("eval_duration") or 0) / 1e9
    rec = {"label": label, "model": model, "ok": ok, "seconds": round(secs, 2), "tokens": tokens,
           "prompt_chars": sum(len(m["content"]) for m in messages),
           "prompt_tokens": done.get("prompt_eval_count"), "output_tokens": done.get("eval_count"),
           "tokens_per_second": round(done["eval_count"] / writing, 1) if writing and done.get("eval_count")
           else round(tokens / secs, 1) if secs else None,
           "cut_short": done.get("done_reason") == "length", "num_ctx": config.NUM_CTX}
    _calls.append(rec)
    del _calls[:-200]                                  # bounded, even if nobody ever asks for them
    ui.perf(label, secs, tokens)
    if CALL_LOG:
        try:
            path = config.DEBUG_FILE.parent / "llm_calls.jsonl"
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a") as f:
                f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **rec}) + "\n")
        except OSError:
            pass


def _progress(label, n, cap, last):
    """Tell the app how many tokens have arrived, at most ~7 times a second."""
    now = time.time()
    if n == 0 or now - last >= 0.15:
        ui.progress(label, n, cap)
        return now
    return last


def _vram_note(model):
    """Tell the player if the model does not fit in GPU memory (the usual cause of slow, hot turns)."""
    try:
        data = httpx.get(f"{config.OLLAMA_URL}/api/ps", timeout=5).json()
    except Exception:
        return
    for m in data.get("models", []):
        if model in (m.get("name"), m.get("model")):
            size, vram = m.get("size", 0), m.get("size_vram", 0)
            if size and vram / size < 0.95:
                print(f"Note: only {int(100 * vram / size)}% of {model} fits in GPU memory; the rest runs on the CPU. "
                      f"Turns will be slow and the laptop will run hot. Try SGM_NUM_CTX=6144 in ~/.config/sgm/env, "
                      f"or a smaller quantization.")


def list_models():
    """Names of the models installed in Ollama (raises if Ollama cannot be reached)."""
    r = httpx.get(f"{config.OLLAMA_URL}/api/tags", timeout=5)
    r.raise_for_status()
    return [m["name"] for m in r.json().get("models", [])]


def warm(model):
    """Load one model into VRAM with the current context and learn whether it accepts think=false.
    Returns an error string, or None when the model is ready."""
    for _ in range(2):
        p = _payload([{"role": "user", "content": "hi"}], False, model=model)
        p["options"]["num_predict"] = 1
        try:
            r = httpx.post(f"{config.OLLAMA_URL}/api/chat", json=p, timeout=900)
        except Exception as e:
            return f"Model warmup failed for {model}: {e}"
        if r.status_code == 400 and "think" in p:
            _think_rejected.add(model)   # this model does not support the think flag
            continue
        if r.status_code != 200:
            return f"Model warmup failed for {model}: HTTP {r.status_code} {r.text[:200]}"
        break
    _vram_note(model)
    return None


def unload(model):
    """Free a model's GPU memory now instead of after KEEP_ALIVE (two models rarely fit in 8 GB)."""
    try:
        httpx.post(f"{config.OLLAMA_URL}/api/generate", json={"model": model, "keep_alive": 0}, timeout=30)
    except httpx.HTTPError:
        pass


def check():
    """Return an error string if Ollama or a model is not ready, else None.
    Also warms the models into VRAM so the first turn is not slow."""
    ui.status("Loading the model")
    try:
        names = list_models()
    except Exception as e:
        return f"Cannot reach Ollama at {config.OLLAMA_URL} ({e}). Is the service running?"
    for model in dict.fromkeys([config.MODEL, config.DIRECTOR_MODEL]):
        if model not in names and f"{model}:latest" not in names:
            return (f"Model '{model}' is not installed. Installed: {', '.join(names) or 'none'}. "
                    f"Set SGM_MODEL (and optionally SGM_DIRECTOR_MODEL) to one of those.")
        err = warm(model)
        if err:
            return err
    return None


def stream_chat(messages):
    """Narrator, streamed. Yields text pieces as the model writes them."""
    ui.status("Narrating")
    t0, n, done = time.time(), 0, None
    last = _progress("Narrating", 0, NARRATION_MAX_TOKENS, 0)
    try:
        with contextlib.closing(_chunks(_payload(messages, True, narrator=True, num_predict=NARRATION_MAX_TOKENS))) as chunks:
            for chunk in chunks:
                piece = chunk.get("message", {}).get("content", "")
                if piece:
                    n += 1
                    last = _progress("Narrating", n, NARRATION_MAX_TOKENS, last)
                    yield piece
                if chunk.get("done"):
                    done = chunk
                    break
                if time.time() - t0 > CALL_DEADLINE:
                    break
    finally:
        _record("Narrating", config.MODEL, t0, n, done=done, messages=messages)


def _cut_to_sentence(text):
    """If the model was stopped mid-sentence, drop the unfinished tail."""
    ends = [text.rfind(c) for c in ".!?"]
    cut = max(ends)
    return text[:cut + 1] if cut >= 40 else text


def generate(messages, max_tokens=NARRATION_MAX_TOKENS, label="Narrating"):
    """Narrator, whole answer at once (used when the narration has to be checked before it is shown)."""
    ui.status(label)
    t0, parts, n, stopped_early, done = time.time(), [], 0, False, None
    last = _progress(label, 0, max_tokens, 0)
    with contextlib.closing(_chunks(_payload(messages, True, narrator=True, num_predict=max_tokens))) as chunks:
        for chunk in chunks:
            piece = chunk.get("message", {}).get("content", "")
            if piece:
                parts.append(piece)
                n += 1
                last = _progress(label, n, max_tokens, last)
            if chunk.get("done"):
                stopped_early, done = chunk.get("done_reason") == "length", chunk
                break
            if time.time() - t0 > CALL_DEADLINE:
                stopped_early = True
                break
    _record(label, config.MODEL, t0, n, done=done, messages=messages)
    text = "".join(parts).strip()
    return _cut_to_sentence(text) if stopped_early else text


def _first_json(text):
    """The first complete JSON object at the start of text, or None. Anything after it is ignored."""
    s = text.lstrip()
    if not s.startswith("{"):
        return None
    try:
        return json.JSONDecoder().raw_decode(s)[0]
    except json.JSONDecodeError:
        return None


def json_chat(messages, schema, temperature=0.2, tries=2):
    """Director: ask for JSON that matches `schema`. Returns a dict, or None if it fails.
    Reading stops the moment the first complete JSON object has arrived, so a model that keeps
    producing blank space after its answer cannot stall the game."""
    label = _label_for(schema)
    for _ in range(tries):
        ui.status(label)
        t0, text, n = time.time(), "", 0
        last = _progress(label, 0, JSON_MAX_TOKENS, 0)
        payload = _payload(messages, True, fmt=schema, temperature=temperature, model=config.DIRECTOR_MODEL,
                           num_predict=JSON_MAX_TOKENS)
        try:
            with contextlib.closing(_chunks(payload)) as chunks:
                obj, done = None, None
                for chunk in chunks:
                    if obj is not None:                 # one look past the answer: Ollama's closing chunk
                        done = chunk if chunk.get("done") else None      # (it carries the prompt size)
                        break
                    piece = chunk.get("message", {}).get("content", "")
                    if piece:
                        text += piece
                        n += 1
                        last = _progress(label, n, JSON_MAX_TOKENS, last)
                    obj = _first_json(text) if text.rstrip().endswith("}") else None
                    if chunk.get("done"):
                        done = chunk
                        break
                    if time.time() - t0 > CALL_DEADLINE:
                        break
                if obj is not None:
                    _record(label, config.DIRECTOR_MODEL, t0, n, done=done, messages=messages)
                    return obj
        except (httpx.HTTPError, json.JSONDecodeError, KeyError):
            pass
        _record(label, config.DIRECTOR_MODEL, t0, n, ok=False, messages=messages)
    return None
