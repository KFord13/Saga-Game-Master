"""Putting the engine's result into words: the narrator's prompt, the audit loop, NPC thoughts."""

import re

from .. import audit, config, llm, scene, tracker, ui
from .base import ENGINE_WRITTEN, OPENING, SLOTS, player_said
from .prompts import NARRATOR_PROMPT, THOUGHT_PROMPT
from .combat import condition, gear
from .advisors import card_gist


# ---------------------------------------------------------------- narrating
CHARS_PER_TOKEN = 3.5   # measured on real prompts: 4.0 to 4.4 characters a token, so 3.5 leaves a margin
LEFT_OUT = []           # what the last prompt had to leave out to fit the context (for the debug record)


def build_prompt(save, state, meta, user_input, lines, extra_pins=()):
    recent = save.recent(config.RECENT_TURNS)
    last_text = recent[-1]["narration"] if recent else ""
    index = save.index()
    p = state["player"]
    pins = (list(state.get("pins", [])) if save.turn_count() < 4 else []) + list(extra_pins)
    skill_texts = []
    for t in p["techniques"]:                        # your own skills: the narrator always knows what they do
        c = index.find(t, kind="skill")
        if c and tracker.name_match(t, c["name"]):
            pins.append(c["id"])
            skill_texts.append(c["text"][:config.PIN_CHAR_LIMIT])
    here = index.find(state["location"])
    local = []                                       # cards about this place and the people in it: part of "here"
    if here and here["kind"] == "location":
        pins.append(here["id"])                      # so people can talk about who rules this place
        local.append(here["text"][:config.PIN_CHAR_LIMIT])
    for npc in state["scene"]["npcs"]:               # and everyone present speaks in character
        c = index.find(npc["name"])
        if c and c["kind"] in ("character", "race"):
            pins.append(c["id"])
            local.append(c["text"][:config.PIN_CHAR_LIMIT])
    cards = index.select(user_input, last_text, pins)
    notes = "\n".join("- " + n for n in meta.get("narrator_notes", []))
    system = NARRATOR_PROMPT + ("\n\nWORLD NOTES:\n" + notes if notes else "")
    digest = tracker.story_digest(state, config.JOURNAL_FACTS, config.STORY_DIGEST_CHARS) or "(nothing older)"
    here_text = [
        "WORLD STATE:\n" + "\n".join(filter(None, [
            ("Player: has no name yet (nobody may call them by a name)" if p.get("nameless") else f"Player: {p['name']}")
            + f", a {ui.kind_text(p)} (level {p['level']}), HP {p['hp']}/{p['max_hp']} ({condition(p)}), "
            f"power {ui.power_text(meta, p)}"
            + (f", {p['coins']} coins" if p.get("coins") else "") + ".",   # left out at 0 so the audit still catches conjured coins
            "Equipped: " + ", ".join(g[0] for g in (gear(p, meta, s) for s in SLOTS) if g) + "."
            if any(gear(p, meta, s) for s in SLOTS) else "",
            f"Pronouns: {p['pronouns']} (others use them when they talk about the player)." if p.get("pronouns") else "",
            (f"Name given by {p['named']['by']}" + (", which binds the player to them as their subordinate."
                                                     if p["named"]["kind"] == "master" else ", as an equal.")) if p.get("named") else "",
            "Background: " + "; ".join(f"{k}: {v}" for k, v in p.get("origin", {}).items() if v and k != "location"),
            ("Skills: " + ", ".join(p["techniques"]) + ".") if p.get("techniques") else "",
            (f"Looks (the player's own description): {p['looks']}") if p.get("looks") else "",
            f"Time: {ui.fmt_clock(state['clock'])}.",
            ("Dead: " + ", ".join(state["dead"]) + ".") if state["dead"] else ""])),
        "SCENE (the only things that exist here):\n" + scene.scene_text(state["scene"]),
        "PEOPLE HERE (what they remember about the player, written by the game):\n"
        + tracker.present_memory(state, state["scene"]),
        "INVENTORY:\n" + tracker.inventory_text(p["inventory"]),
        "ACTIVE QUESTS:\n" + tracker.quests_text(state),
    ]
    recent_facts = "RECENT FACTS (authoritative, written by the game):\n" + tracker.facts_text(state, config.JOURNAL_FACTS)
    essentials, note = (save.get_kv("essentials") or "").strip(), (save.get_kv("note") or "").strip()
    style = ("STYLE REFERENCE ONLY (do not continue events from it; the facts above are what happened):\n"
             + "\n".join(ENGINE_WRITTEN.sub("", t["narration"]).strip() for t in recent)) if recent else ""
    said = player_said(user_input)

    def compose():
        facts = "\n\n".join([
            *here_text, "STORY SO FAR (older facts, condensed):\n" + digest, recent_facts,
            *(["PLOT ESSENTIALS (background the player wrote: lore, not presence; people named here are "   # known like a card
               "NOT here unless SCENE lists them):\n" + essentials] if essentials else []),
            "CARDS (background lore only; people named here are NOT present unless SCENE lists them):\n" + (cards or "(none)")])
        user = (facts + "\n\n" + style
                + (f"\n\nAUTHOR'S NOTE (how the player wants the story told: style only, never a fact; it changes nothing "
                   f"that happens): {note}" if note else "")
                + f"\n\nPLAYER ATTEMPT: {user_input}"
                + (f"\n\nPLAYER SAID (the game has already written this line; do not repeat it): {said}" if said else "")
                + "\n\nENGINE RESULT (binding):\n"
                + ("\n".join(lines) or "(no mechanical event)") + "\n\nNarrate only this result, in the allowed style."
                + (" This is the opening: describe the starting surroundings using only the SCENE facts, then narrate the ENGINE RESULT."
                   if user_input == OPENING else ""))
        return facts, user

    facts, user = compose()
    # Insurance: Ollama silently cuts the START of a prompt that is too long, and the rules are there. No playtest
    # prompt has come close (69% of the context at most), but a long game may. Lowest priority goes first.
    room, left_out = int((config.NUM_CTX - llm.NARRATION_MAX_TOKENS - 150) * CHARS_PER_TOKEN), []
    if len(system) + len(user) > room:
        digest, left_out = "(left out this turn: no room)", ["the older story digest"]
        facts, user = compose()
        over = len(system) + len(user) - room
        if over > 0:                                 # whole cards only; the least relevant ones are last
            cards = cards[:max(0, len(cards) - over)].rpartition("\n")[0]
            left_out.append("the least relevant story cards")
            facts, user = compose()
            if len(system) + len(user) > room and style:
                style = ""
                left_out.append("the style reference")
                facts, user = compose()
    LEFT_OUT[:] = left_out
    known = audit.known_words(
        facts, user_input, "\n".join(lines),
        " ".join(c["name"] + " " + " ".join(c["keywords"]) for c in index.cards))
    vocab = audit.known_words(facts, user_input, "\n".join(lines))
    audit_facts = facts + "\n\nENGINE RESULT:\n" + "\n".join(lines) + "\n\nPLAYER TEXT: " + user_input
    # canon characters who are not here (and not part of this turn's result) may be talked about, never act
    here_now = {n["name"].lower() for n in state["scene"]["npcs"]} | {p["name"].lower()}
    result = "\n".join(lines).lower()
    absent = [c["name"] for c in index.cards if c["kind"] == "character" and not c.get("deprecated")
              and c["name"].lower() not in here_now and c["name"].lower() not in result]
    # What is really here, for the audit's "invented people or place" rule: the scene, the people, what just
    # happened, and the cards of this place, of the people present and of your own skills. NOT the lore cards a
    # keyword pulled in: a card about a far city does not put a crowd here. Built from the facts themselves,
    # not from the prompt text, so that headings like "People present: none" do not count as people.
    sc = state["scene"]
    grounds = audit.known_words(
        sc["location"], sc["summary"], sc.get("mood", ""), (scene.shop_here(sc) or {}).get("name", ""),
        *sc["features"], *sc.get("changes", []), *sc.get("ambient", []),
        *(f"{x['name']} {x['desc']}" for x in scene.visible_items(sc)), *(f"{n['name']} {n['desc']}" for n in sc["npcs"]),
        *(f"{e['label']} {e['leads_to']}" for e in sc["exits"]),
        p["name"], ui.kind_text(p), " ".join(i["name"] for i in p["inventory"]), tracker.quests_text(state),
        tracker.facts_text(state, config.JOURNAL_FACTS), user_input, "\n".join(lines), *local, *skill_texts)
    if sc["npcs"]:
        grounds |= audit.REFERENTS                   # "the creature", "the figure": someone is here to point at
    earlier = "\n".join(ENGINE_WRITTEN.sub("", t["narration"]) for t in recent)
    return system, user, audit_facts, known, vocab, absent, grounds, earlier


def npc_thought(save, state, meta, text, story, pins, thinker):
    """One short private thought for the person this turn was aimed at. Written by the model in its own
    small call (the narrator would not keep the format), then formatted and audited by the engine.
    Returns "(Name thinks: ...)", or "" if the thought broke the rules."""
    who, feeling = thinker
    card = save.index().find(re.sub(r"^the trader at ", "", who))
    gist = card_gist(card, 1000) if card and card["kind"] in ("character", "race") else "an ordinary person of this world"
    p = state["player"]
    player = (f"{p['name']} ({p['pronouns']}), " if p.get("pronouns") else f"{p['name']}, ") + f"a {ui.kind_text(p)}, {ui.power_text(meta, p)}" + (f", skills: {', '.join(p['techniques'])}" if p["techniques"] else "")
    msgs = [{"role": "system", "content": THOUGHT_PROMPT.format(who=who, feeling=feeling, card=gist, player=player,
                                                                result=" ".join(story))},
            {"role": "user", "content": "The thought:"}]
    raw = llm.generate(msgs, max_tokens=60, label="Writing a thought").strip().strip('"“”*').strip()
    thought = (audit.sentences(raw) or [""])[0][:200].strip()
    if (len(thought.split()) < 4 or thought.lower().startswith((who.lower(), "he ", "she "))
            or re.search(r"(?<![\w'])" + re.escape(who) + r"(?![\w])", thought, re.I) or '"' in thought):
        return ""                                      # too thin, or about themselves in the third person, or quoting
    if config.AUDIT != "off":
        _, _, _, known, vocab, absent, *_ = build_prompt(save, state, meta, text, story, pins)
        if audit.check(thought, "", known | audit.known_words(gist), vocab | audit.known_words(gist), absent):
            return ""
    return f"({who[0].upper() + who[1:]} thinks: {thought})"


def plain_narration(state, lines):
    out = [re.sub(r"^\[[A-Z ]+\]\s*", "", l) for l in lines
           if "d20(" not in l and not l.startswith(("[INSIGHT]", "[THOUGHT]"))]
    if any(l.startswith("[LOOK]") or l.startswith("[SCENE]") for l in lines):
        out.append(state["scene"]["summary"])
    return " ".join(out)


def narrate(save, state, meta, user_input, lines, trace=None, pins=()):
    """Returns (narration, removed_count, rejected). A draft that breaks the rules is rewritten up to
    AUDIT_RETRIES times. If it still breaks them, the bad sentences are deleted and the rest is kept.
    Only if almost nothing is left does the game fall back to plain engine text. Style problems
    (talking about the player in the third person, copying an old sentence) ask for a rewrite but never
    delete anything."""
    system, user, facts, known, vocab, absent, grounds, earlier = build_prompt(save, state, meta, user_input, lines, pins)
    name = state["player"]["name"]
    problems, draft = [], ""
    for _ in range(config.AUDIT_RETRIES + 1):
        u = user if not problems else (user + "\n\nYOUR LAST DRAFT BROKE THE RULES: "
                                       + "; ".join(p for _, p in problems[:4])
                                       + ". Rewrite it using only the facts above, and nothing new.")
        draft = llm.generate([{"role": "system", "content": system}, {"role": "user", "content": u}])
        problems = audit.check(draft, facts, known, vocab, absent, grounds, earlier) + audit.style_problems(draft, name)
        if trace is not None:
            trace.append({"draft": draft, "problems": [p for _, p in problems]})
        if not problems:
            return draft, 0, False
    hard = [x for x in problems if x[0] != -2 and not x[1].startswith(audit.REPEAT)]
    if not hard:
        return draft, 0, False                    # only the style problem is left: keep the draft
    cleaned = audit.scrub(draft, hard)
    judged = any(i == -1 for i, _ in hard)        # the judge layer flagged something it cannot point to
    if len(cleaned) >= 30 and not judged:
        return cleaned, len({i for i, _ in hard if i >= 0}), False
    return plain_narration(state, lines), 0, True
