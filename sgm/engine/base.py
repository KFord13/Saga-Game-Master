"""Constants and small helpers that every part of the engine uses."""

import re

from .. import world


OPENING = "[The story begins.]"
TIME_COST = {"attack": 5, "check": 10, "talk": 10, "help": 30, "travel": 240, "rest": 480, "search": 20, "look": 1,
             "take": 1, "drop": 1, "use": 1, "quest": 15, "buy": 5, "sell": 5, "evolve": 60, "insight": 0, "recruit": 10, "dismiss": 5,
             "equip": 1, "unequip": 1, "defend": 1, "name": 10, "be_named": 10, "other": 10}
SELL_RATE = 0.5      # traders pay half the listed price
DEFEND_AC = 5        # a raised guard: worth one power tier against the attacks that come right after
SLOTS = world.SLOTS
SKILL_KINDS = ("attack", "check", "search", "other", "insight")    # actions where naming a skill means using it
GENERAL = {"here", "place", "area", "surroundings", "around", "situation", "everything", "room"}
ADVISOR_TEXT = re.compile(r"《[^》]*》|^⟐.*$", re.M)     # the advisor's words: written by the engine, never imitated


# Everything the engine wrote into a saved narration (the advisor, people's thoughts, your own spoken line).
# Kept out of the narrator's style reference: it copies what it sees there.
ENGINE_WRITTEN = re.compile(r'《[^》]*》|^⟐.*$|^\(.+? thinks?: .*\)\s*$|^You say, ".*"\s*$', re.M)


class Result:
    def __init__(self):
        self.lines, self.events, self.facts, self.refused = [], [], [], False
        self.pins = []          # story cards the narrator must see this turn (a skill used, a name asked about)
        self.thinker = None     # (name, how they feel): the person this turn was aimed at, who gets a thought
        self.lead = ""          # engine-written story text shown before the narration (a world's opening)


def looks_like_name(text, target):
    m = re.search(re.escape(target), text, re.I)
    return bool(m) and m.group(0)[:1].isupper()


SAID = re.compile(r'"([^"]+)"|“([^”]+)”')


def player_said(text):
    """The player's own spoken words (the quoted parts of what they typed) as the line the engine writes into
    the story: You say, "Where is the guild?" Empty when nothing is quoted. The narrator never writes it."""
    parts = [p.strip().rstrip(",;:").strip() for m in SAID.findall(text or "") for p in m if p]
    parts = [p if p.endswith((".", "!", "?", "…")) else p + "." for p in parts if p.strip(".")]
    return f'You say, "{" ".join(parts)}"' if parts else ""


def speech(text):
    """What Say mode sends: the text as words said aloud (say "..."), unless it already is that."""
    t = text.strip()
    if not t or re.match(r'say\s+["“]', t, re.I):
        return t
    return 'say "' + t.strip('"“”').replace('"', "'") + '"'
