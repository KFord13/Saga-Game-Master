"""All game math lives here. The LLM never touches this file's results."""
import re

STATS = ["str", "dex", "con", "int", "wis", "cha"]
# What each ability means (the D&D names, as in Baldur's Gate 3), with plain help for the character sheet
STAT_NAMES = {"str": "Strength", "dex": "Dexterity", "con": "Constitution", "int": "Intelligence", "wis": "Wisdom",
              "cha": "Charisma"}
STAT_HELP = {"str": "hitting hard, forcing, lifting", "dex": "dodging, sneaking, escaping, aiming",
             "con": "how much punishment you can take (HP)", "int": "magic, knowledge, figuring things out",
             "wis": "noticing hidden things, reading people", "cha": "persuading, bluffing, leading"}
# The 18 skills and the ability each one uses. Being trained (proficient) in one adds the proficiency bonus.
SKILLS = {"Athletics": "str", "Acrobatics": "dex", "Sleight of Hand": "dex", "Stealth": "dex", "Arcana": "int",
          "History": "int", "Investigation": "int", "Nature": "int", "Religion": "int", "Animal Handling": "wis",
          "Insight": "wis", "Medicine": "wis", "Perception": "wis", "Survival": "wis", "Deception": "cha",
          "Intimidation": "cha", "Performance": "cha", "Persuasion": "cha"}
# Which skill a check uses, read by the engine from the player's own words (no model call). First match wins.
SKILL_WORDS = [(k, re.compile(r"\b(?:" + rx + r")", re.I)) for k, rx in (
    ("Stealth", r"sneak|hide|hiding|stealth|quietly|unseen|unnoticed|creep|tiptoe"),
    ("Sleight of Hand", r"pickpocket|steal|pick (?:the |a )?lock|lockpick|palm|swipe|slip (?:it|the)"),
    ("Acrobatics", r"balance|tumble|flip|dodge|somersault|acrobat|vault|land on"),
    ("Athletics", r"climb|jump|leap|swim|lift|push|shove|break|force|grapple|wrestle|carry|haul|kick (?:the |a )?door"),
    ("Medicine", r"heal|bandage|treat|wound|tend|diagnos|first aid|stabili"),
    ("Animal Handling", r"tame|soothe|calm the|ride|befriend the (?:animal|beast|wolf|horse)"),
    ("Survival", r"track|forage|hunt|navigat|find (?:the |a |my )?way|make camp|follow the trail"),
    ("Insight", r"read (?:his|her|their|its)|tell if|lying|sense (?:his|her|their|motive|intent)|trust (?:him|her|them)"),
    ("Perception", r"listen|look for|spot|notice|watch for|keep watch|hear|scan the|sniff"),
    ("Investigation", r"investigat|examine|inspect|search|study|clue|deduce|figure out|analy"),
    ("Arcana", r"magic|spell|arcane|rune|magicule|sorcer|enchant|ward"),
    ("History", r"histor|legend|recall|remember|lore|ancient"),
    ("Religion", r"\bgod|holy|church|divine|pray|ritual|shrine"),
    ("Nature", r"plant|herb|mushroom|weather|terrain|wildlife"),
    ("Deception", r"\blie\b|lying to|bluff|deceive|trick|disguise|pretend|fool"),
    ("Intimidation", r"threaten|intimidat|scare|menace|glare|frighten|bully"),
    ("Performance", r"sing|dance|perform|play (?:a|the|my) |entertain|recite"),
    ("Persuasion", r"persuade|convince|negotiate|haggle|bargain|plead|charm|reason with|ask nicely"))]
POINT_COST = {8: 0, 9: 1, 10: 2, 11: 3, 12: 4, 13: 5, 14: 7, 15: 9}    # Baldur's Gate 3 / D&D point-buy
POINT_BUDGET = 27


def skill_for(text):
    """The skill a check uses, from the player's words ("sneak past" -> Stealth), or None."""
    return next((k for k, rx in SKILL_WORDS if rx.search(text or "")), None)


def trained(actor, skill):
    """Proficient in this skill? A character from before 0.14 has no list and counts as trained in everything,
    so old saves roll exactly as before."""
    profs = actor.get("proficient")
    return profs is None or skill in profs


DC_TABLE = {"trivial": 5, "easy": 10, "medium": 15, "hard": 20, "very_hard": 25, "impossible": 30}
SKILL_BONUS = 5      # added to the d20 total when the player uses a skill they really have


def mod(score):
    return (score - 10) // 2


def proficiency(level):
    return 2 + (level - 1) // 4


def chance(need, auto_win=True):
    """Percent chance that d20 + modifiers reaches a target, where the d20 must roll `need` or more.
    A natural 1 always fails; a natural 20 always succeeds when auto_win."""
    wins = sum(1 for r in range(1, 21) if r != 1 and (r >= need or (r == 20 and auto_win)))
    return wins * 5


def check(rng, actor, stat, difficulty, bonus=0, skill=None):
    """d20 + ability mod + proficiency if trained (+ a special skill's bonus) vs a DC. With a `skill` (Stealth,
    Persuasion...) its ability is used and the proficiency counts only if the actor is trained in it; without one
    it is a plain ability check. Nat 1 always fails. Nat 20 always succeeds, except on 'impossible' tasks."""
    dc = DC_TABLE[difficulty]
    stat = SKILLS[skill] if skill else stat
    m = mod(actor["stats"][stat])
    prof = proficiency(actor["level"]) if trained(actor, skill) else 0
    odds = chance(dc - m - prof - bonus, difficulty != "impossible")
    roll = rng.randint(1, 20)
    total = roll + m + prof + bonus
    if roll == 1:
        ok, tag = False, "NATURAL 1, CRITICAL FAILURE"
    elif roll == 20 and difficulty != "impossible":
        ok, tag = True, "NATURAL 20, CRITICAL SUCCESS"
    else:
        ok = total >= dc
        tag = "SUCCESS" if ok else "FAILURE"
    line = (f"{skill + ' (' + stat.upper() + ')' if skill else stat.upper()} check ({difficulty}, DC {dc}, {odds}% chance): "
            f"d20({roll}) {m:+d} STAT" + (f" {prof:+d} PROF" if prof else "") + (f" {bonus:+d} SKILL" if bonus else "")
            + f" = {total} -> {tag}")
    return {"roll": roll, "total": total, "dc": dc, "success": ok, "chance": odds, "line": line}


def attack(rng, atk, dfn, bonus=0):
    """Attack roll vs armor class. Power tier gaps swing both the roll (+/-5 per
    tier) and the damage (x3 per tier up, /3 per tier down), so a level 1 hero
    cannot beat a god by luck. A weapon (atk["weapon"]) adds to the roll and the damage."""
    stat = "str" if atk["stats"]["str"] >= atk["stats"]["dex"] else "dex"
    m = mod(atk["stats"][stat])
    prof = proficiency(atk["level"])
    weapon = atk.get("weapon", 0)
    gap = atk["tier"] - dfn["tier"]
    tier_bonus = 5 * gap
    odds = chance(dfn["ac"] - m - prof - tier_bonus - bonus - weapon)
    roll = rng.randint(1, 20)
    total = roll + m + prof + tier_bonus + bonus + weapon
    hit = roll == 20 or (roll != 1 and total >= dfn["ac"])
    damage = 0
    dmg_part = ""
    if hit:
        dice_sum = rng.randint(1, 8) + (rng.randint(1, 8) if roll == 20 else 0)
        raw = max(1, dice_sum + m + weapon)
        damage = raw * (3 ** gap) if gap >= 0 else raw // (3 ** (-gap))
        dmg_part = f" | damage {raw} with tier scaling = {damage}"
    verdict = "CRITICAL HIT" if roll == 20 else ("HIT" if hit else "MISS")
    line = (f"{atk['name']} attacks {dfn['name']} ({odds}% to hit): d20({roll}) {m:+d} {stat.upper()} "
            f"{prof:+d} PROF {tier_bonus:+d} TIER" + (f" {bonus:+d} SKILL" if bonus else "")
            + (f" {weapon:+d} WEAPON" if weapon else "")
            + f" = {total} vs AC {dfn['ac']} -> {verdict}{dmg_part}")
    return {"hit": hit, "damage": damage, "chance": odds, "line": line}
