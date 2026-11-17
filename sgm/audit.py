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
    # sounds and hints that someone is about to arrive: an event the engine did not roll
    (r"\b(approaching|sound of) (foot|hoof)(steps|beats)\b", "arrival the game did not roll"),
    (r"\bfootsteps (approach|draw|grow)\w*\b", "arrival the game did not roll"),
    (r"\bheading (this|your) way\b", "arrival the game did not roll"),
    (r"\b(whatever('s| is)|something is|someone is) coming\b", "arrival the game did not roll"),
]]
# The narrator copying the game's own notes into the story: a section header, the status line, or talk about
# "the engine". Seen in real openings ("SCENE DESCRIPTION:", "Vine, male Slime (level 1), HP 13/13 (unhurt)").
LEAKS = [re.compile(p) for p in (
    r"^\W*(?:SCENE|WORLD STATE|WORLD NOTES|YOU ARE|INVENTORY|ENGINE RESULT|PLAYER ATTEMPT|PLAYER SAID|CARDS|RECENT FACTS|"
    r"STORY SO FAR|PEOPLE HERE|ACTIVE QUESTS|STYLE REFERENCE|AUTHOR'S NOTE|PLOT ESSENTIALS)\b",
    r"\bHP (?:is )?\d+ ?/ ?\d+", r"\(level \d+\)", r"(?i)\b(?:you are|you're) a level \d+\b", r"\bDay \d+,? \d{1,2}:\d\d\b", r"[\d,]{3,} ?\([A-FS]\+?\)",
    r"(?i)\b(?:the engine|engine result|mechanical event|player (?:action|character|input|attempt)|the narrator)\b")]
# Objects a narrator loves to conjure. Allowed only if the word is in the scene, inventory, cards or your text.
OBJECT_WORDS = {"sword", "dagger", "knife", "axe", "bow", "arrow", "spear", "wand", "shield", "armor", "armour",
                "helmet", "potion", "scroll", "coin", "treasure", "gem", "amulet", "lantern", "rope", "backpack",
                "chest"}

# People, creatures and places a narrator likes to add to a scene that does not have them ("a group of
# students walks past", "the smell of bread from a nearby bakery"). A word here is flagged when nothing of its
# kind is really here (see ungrounded). The lists are tuned on tests/labeled_narration.json: real sentences,
# labeled by hand. Left out on purpose, because real narrations use them innocently: man, woman, person,
# creature, group, chamber, spirit, tower ("he towers"), forge ("forge ahead"), stable, mine, quarter, bird.
PEOPLE_WORDS = set("""people child children boy girl kid crowd throng stranger guard soldier knight sentry merchant vendor
    shopkeeper trader peddler villager townsfolk townspeople traveler traveller adventurer student worker laborer
    farmer mage priest servant maid clerk bandit thief beggar passerby passersby resident citizen patron customer
    shopper onlooker bystander pedestrian riser bustle bustling goblin orc ogre dwarf elf lizardman human demon
    wolf horse dog cat rat figure beast monster animal""".split())
PLACE_WORDS = set("""room hall guildhall corridor cellar kitchen bedroom building house hut cabin shop store stall booth inn tavern
    temple shrine church castle palace fortress barracks workshop smithy bakery office barn warehouse library school
    academy arena market marketplace bazaar square plaza courtyard street alley district road bridge gate harbor
    dock camp village town city garden farm ruin""".split())
# Words for the same kind of thing: if the scene has one of a group, the others are fine too ("townsfolk going
# about their day" is here: then "people", "passers-by" and "the crowd" are no invention).
GROUPS = [set(g.split()) for g in (
    "people person crowd throng townsfolk townspeople villager citizen resident passerby passersby onlooker bystander "
    "pedestrian shopper customer patron riser bustle bustling",
    "merchant vendor shopkeeper trader peddler seller", "guard sentry soldier knight watchman",
    "child children boy girl kid", "traveler traveller adventurer wanderer", "town city village capital settlement hamlet",
    "shop store stall booth market marketplace bazaar", "room chamber", "street road alley lane", "inn tavern",
    "temple shrine church", "castle palace fortress", "school academy", "square plaza courtyard")]
GROUP_OF = {w: g for g in GROUPS for w in g}
REFERENTS = {"figure", "beast", "monster", "animal"}     # ways to point at whoever IS here: fine unless nobody is
NOT_REAL = {"no", "any", "without", "potential", "like"}  # "no other people around", "for potential customers"
IDIOMS = re.compile(r"\b(?:off|on|your|his|her|their|my) guard\b|\broom (?:to|for)\b", re.I)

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
        if any(rx.search(sentence) for rx in LEAKS):
            probs.append("copied the game's notes: tell the story, never repeat headers, stats or rules")
        known_stems = {stem(w) for w in vocab}
        for w in WORD.findall(sentence):
            if stem(w) in OBJECT_WORDS and stem(w) not in known_stems:
                probs.append(f"invented object: {w.lower()}")
                break
    return probs


def check(narration, facts, known, vocab=None, absent=(), grounds=None, earlier=""):
    """Return a list of (sentence_index, problem). Index -1 means the whole narration (judge layer).
    `absent` are canon characters who are not here: they may be mentioned, but not act.
    `grounds` are the words of what is really here (see ungrounded); None skips that rule.
    `earlier` is the text of the last narrations: copying a sentence from them is a problem."""
    vocab = vocab if vocab is not None else known
    acting = re.compile(r"(?<![\w'’])(" + "|".join(map(re.escape, sorted(absent, key=len, reverse=True)))
                        + r")\s+(?:" + NAME_VERBS + r")\b") if absent else None
    out, text, pos = [], narration or "", 0
    masked = QUOTED.sub(lambda q: " " * len(q.group(0)), text)   # same length, so sentence offsets still line up
    rules = config.AUDIT in ("rules", "strict")
    old_sentences = {plain(s) for s in sentences(earlier)} if rules and earlier else set()
    for i, s in enumerate(sentences(narration)):
        out += [(i, p) for p in sentence_problems(s, known, vocab)]
        start = text.find(s, pos)
        pos = start + len(s)
        m = acting.search(masked[start:pos]) if acting else None   # dialogue may name them; only acting is flagged
        if m:
            out.append((i, f"{m.group(1)} is not here and cannot act"))
        if rules and grounds is not None:
            new = ungrounded(masked[start:pos], grounds)
            if new:
                out.append((i, f"invented people or place: '{new[0][1]}' is not in the SCENE"))
        if old_sentences and repeated(s, old_sentences):
            out.append((i, REPEAT + " word for word: describe this moment in new words"))
    if config.AUDIT == "strict" and not out:
        out += [(-1, v) for v in llm_violations(facts, narration)]
    return out


def ungrounded(narration, allowed):
    """Sentences that bring in people, creatures or places the scene does not have, as (sentence, word).
    `allowed` are the words of what is really here: the scene, the engine result, the player's own text, and
    the cards of this place and the people in it. Spoken words are skipped: people may talk about anyone."""
    stems = {stem(w) for w in allowed}
    out = []
    for s in sentences(QUOTED.sub(" ", narration or "")):
        words = WORD.findall(IDIOMS.sub(" ", s))
        for i, w in enumerate(words):
            kind = stem(w)
            if kind not in PEOPLE_WORDS and kind not in PLACE_WORDS:
                continue
            if any(x.lower() in NOT_REAL for x in words[max(0, i - 2):i]):
                continue
            if not any(stem(m) in stems for m in GROUP_OF.get(kind, (kind,))):
                out.append((s.strip(), w.lower()))
                break
    return out


REPEAT = "repeats an earlier narration"     # asks for a rewrite, never deletes: an old sentence may still be true


def plain(sentence):
    """A sentence reduced to its words, for comparing two of them."""
    return " ".join(WORD.findall(sentence.lower()))


def repeated(sentence, earlier):
    """True when the narrator copied a whole sentence (5 words or more) from an earlier narration, or began
    with one: it treats its own old text as something to continue. `earlier` is a set of plain() sentences."""
    words = plain(sentence)
    return words.count(" ") >= 4 and (words in earlier or any(e.count(" ") >= 4 and words.startswith(e + " ") for e in earlier))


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
