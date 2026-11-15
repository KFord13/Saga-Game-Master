"""Checks a narration before the player sees it.

Mechanical layer (default, no model call), applied sentence by sentence:
  - invented names: a capitalized name that appears nowhere in the facts the narrator was given
  - invented objects: weapon, potion, treasure words that are not in the scene, inventory or your own text
  - sudden events and time skips: "suddenly", "out of nowhere", "hours later", "the next morning"
Offending sentences are deleted. The rest of the narration is kept.

Judge layer (SGM_AUDIT=strict): the model is asked to list unsupported events. Optional, slow, jumpy."""
import re

from . import config, llm

COMMON = {"i", "i'm", "i'll", "i'd", "i've", "oh", "ah", "ok", "okay", "yes", "no", "day", "hmm", "well"}
WORD = re.compile(r"[A-Za-z][A-Za-z'’\-]*")
CAP = re.compile(r"(?<![\w'’\-])([A-Z][A-Za-z'’\-]+)")

PATTERNS = [(re.compile(p, re.I), label) for p, label in [
    (r"\b(hours?|days?|weeks?|minutes?) (later|pass(es|ed)?)\b", "time skip"),
    (r"\b(the )?next (day|morning|evening|night)\b", "time skip"),
    (r"\bthat (night|evening|afternoon)\b", "time skip"),
    (r"\bby (nightfall|dawn|dusk)\b", "time skip"),
    (r"\bsuddenly\b", "sudden event"),
    (r"\bout of nowhere\b", "sudden event"),
    (r"\bwithout warning\b", "sudden event"),
    (r"\bjust then\b", "sudden event"),
    (r"\ball of a sudden\b", "sudden event"),
]]
# Objects a narrator loves to conjure. Allowed only if the word is in the scene, inventory, cards or your text.
OBJECT_WORDS = {"sword", "dagger", "knife", "axe", "bow", "arrow", "spear", "wand", "shield", "armor", "armour",
                "helmet", "potion", "scroll", "coin", "treasure", "gem", "amulet", "lantern", "rope", "backpack",
                "chest"}

# People, creatures and places a narrator likes to add to a scene that does not have them ("a group of
# students walks past", "you step out of your room"). NOT enforced yet: ungrounded() only counts them for
# the playtests. They become a rule once its accuracy has been measured on real narrations.
PEOPLE_WORDS = {"man", "men", "woman", "women", "boy", "girl", "child", "children", "kid", "people", "person", "crowd",
                "group", "figure", "stranger", "guard", "soldier", "knight", "merchant", "vendor", "shopkeeper", "trader",
                "villager", "townsfolk", "townspeople", "traveler", "traveller", "adventurer", "student", "worker",
                "laborer", "farmer", "mage", "priest", "elder", "servant", "maid", "clerk", "bandit", "thief", "beggar",
                "passerby", "passersby", "resident", "citizen", "patron", "customer", "onlooker", "bystander", "human",
                "goblin", "orc", "ogre", "dwarf", "elf", "lizardman", "wolf", "beast", "monster", "creature", "animal",
                "bird", "rat", "horse", "dog", "cat", "demon", "spirit"}
PLACE_WORDS = {"room", "chamber", "hall", "corridor", "cellar", "building", "house", "hut", "cabin", "tower", "shop", "store",
               "stall", "inn", "tavern", "temple", "shrine", "church", "castle", "palace", "fortress", "barracks", "workshop",
               "forge", "smithy", "stable", "barn", "warehouse", "library", "school", "academy", "arena", "market",
               "marketplace", "square", "plaza", "street", "alley", "district", "quarter", "road", "bridge", "gate",
               "harbor", "dock", "camp", "village", "town", "city", "site", "garden", "courtyard", "farm", "mine", "ruin"}

# A name at the very start of a sentence ("Zorgblat laughs.") looks like ordinary grammar, so it is only
# flagged when it is followed by a verb that people do and it is not a pronoun, a plural noun or a known name.
SKIP_START = COMMON | {"he", "she", "they", "it", "you", "we", "there", "this", "that", "someone", "everyone",
                       "nobody", "somebody", "anyone", "one", "each", "both", "all", "some", "many", "few", "the", "a", "an"}
NAME_VERBS = ("laughs|says|speaks|grunts|smiles|nods|shouts|steps|walks|approaches|appears|arrives|turns|growls|"
              "whispers|asks|replies|looks|stares|grins|sighs|waves|bows|enters|emerges|draws|attacks|calls|cries|"
              "snarls|mutters|frowns|chuckles|barks|hisses|bellows|snorts|scoffs|laughed|said|spoke|nodded|smiled|thinks")
QUOTED = re.compile(r"[\"“《][^\"”》]*[\"”》]")      # dialogue, and an advisor skill's 《 》 words
INITIAL_NAME = re.compile(r"^[\"“‘']?([A-Z][a-z]+)(?:\s+[A-Z][a-z]+)?\s+(?:" + NAME_VERBS + r")\b")

AUDIT_SCHEMA = {"type": "object", "properties": {"violations": {"type": "array", "items": {"type": "string"}}},
                "required": ["violations"]}
AUDIT_PROMPT = """You are a continuity checker for a text adventure. FACTS lists everything that exists and everything that happened. NARRATION was written from them.
List only SERIOUS problems:
- a new named character, creature, place or important object that is not in FACTS
- a major event, discovery or reward that is not in FACTS or the ENGINE RESULT
- hours or days passing, or a new scene starting
Do NOT list: scenery, atmosphere, minor details, sounds, smells, weather, a character greeting or speaking when the PLAYER TEXT asked to talk to them, or anything that is in FACTS.
If there are no serious problems, reply {{"violations": []}}. Reply with JSON only.

FACTS:
{facts}

NARRATION:
{narration}"""


def known_words(*texts):
    out = set()
    for t in texts:
        for w in WORD.findall(t or ""):
            out.add(re.sub(r"['’]s$", "", w.lower()))
    return out


def stem(w):
    w = w.lower()
    return w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w


def sentences(text):
    return [p for p in re.split(r"(?<=[.!?])\s+|\n+", (text or "").strip()) if p.strip()]


def unknown_names(narration, known):
    bad = []
    for m in CAP.finditer(narration):
        word = m.group(1)
        before = narration[:m.start()].rstrip()
        if not before or before[-1] in ".!?\n\"“”‘'《》":
            continue                        # sentence start or a quote mark: the capital is just grammar
        w = re.sub(r"['’]s$", "", word.lower())
        if w in known or w in COMMON or word.isupper():
            continue
        if w not in bad:
            bad.append(w)
    return [b.title() for b in bad]


def sentence_problems(sentence, known, vocab):
    probs = [f"invented name: {n}" for n in unknown_names(sentence, known)]
    if "《" in sentence or "⟐" in sentence:
        probs.append("the advisor skill's words are written by the game, not the narrator")
    m = INITIAL_NAME.match(sentence)
    if m:
        w = m.group(1).lower()
        if w not in known and w not in SKIP_START and not w.endswith("s") and f"invented name: {m.group(1)}" not in probs:
            probs.append(f"invented name: {m.group(1)}")
    if config.AUDIT in ("rules", "strict"):
        for rx, label in PATTERNS:
            if rx.search(sentence):
                probs.append(f"{label}: '{rx.search(sentence).group(0)}'")
        known_stems = {stem(w) for w in vocab}
        for w in WORD.findall(sentence):
            if stem(w) in OBJECT_WORDS and stem(w) not in known_stems:
                probs.append(f"invented object: {w.lower()}")
                break
    return probs


def check(narration, facts, known, vocab=None, absent=()):
    """Return a list of (sentence_index, problem). Index -1 means the whole narration (judge layer).
    `absent` are canon characters who are not here: they may be mentioned, but not act."""
    vocab = vocab if vocab is not None else known
    acting = re.compile(r"(?<![\w'’])(" + "|".join(map(re.escape, sorted(absent, key=len, reverse=True)))
                        + r")\s+(?:" + NAME_VERBS + r")\b") if absent else None
    out, text, pos = [], narration or "", 0
    masked = QUOTED.sub(lambda q: " " * len(q.group(0)), text)   # same length, so sentence offsets still line up
    for i, s in enumerate(sentences(narration)):
        out += [(i, p) for p in sentence_problems(s, known, vocab)]
        start = text.find(s, pos)
        pos = start + len(s)
        m = acting.search(masked[start:pos]) if acting else None   # dialogue may name them; only acting is flagged
        if m:
            out.append((i, f"{m.group(1)} is not here and cannot act"))
    if config.AUDIT == "strict" and not out:
        out += [(-1, v) for v in llm_violations(facts, narration)]
    return out


def ungrounded(narration, allowed):
    """Sentences that bring in people, creatures or places the scene does not have, as (sentence, word).
    `allowed` are the words of the scene, the engine result and the player's own text. Spoken words are
    skipped: people may talk about anyone. A measure for the playtests, not (yet) a rule."""
    stems = {stem(w) for w in allowed}
    out = []
    for s in sentences(QUOTED.sub(" ", narration or "")):
        for w in WORD.findall(s):
            if (stem(w) in PEOPLE_WORDS or stem(w) in PLACE_WORDS) and stem(w) not in stems:
                out.append((s.strip(), w.lower()))
                break
    return out


def scrub(narration, problems):
    """Delete the flagged sentences and keep the rest."""
    bad = {i for i, _ in problems if i >= 0}
    return " ".join(s for i, s in enumerate(sentences(narration)) if i not in bad)


def llm_violations(facts, narration):
    res = llm.json_chat([{"role": "system", "content": AUDIT_PROMPT.format(facts=facts, narration=narration)},
                         {"role": "user", "content": "Check it."}], AUDIT_SCHEMA, temperature=0.0)
    if res is None:
        return []        # the checker failed; do not block the game on it
    return [v for v in res.get("violations", []) if isinstance(v, str) and v.strip()]


def style_problems(narration, player_name):
    """The narrator must say "you". Naming the player outside dialogue is a style problem: it asks
    for a rewrite but never deletes sentences. Reported with index -2."""
    if not player_name:
        return []
    outside = QUOTED.sub(" ", narration)   # ignore quoted dialogue and the advisor's words
    if re.search(r"(?<![\w'’])" + re.escape(player_name) + r"(?![\w])", outside):
        return [(-2, f"third person: address the player as 'you', not '{player_name}'")]
    return []
