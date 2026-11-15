"""All game math lives here. The LLM never touches this file's results."""

STATS = ["str", "dex", "con", "int", "wis", "cha"]
# What each stat means, in plain words (shown on the character sheet and in character creation)
STAT_NAMES = {"str": "Strength", "dex": "Agility", "con": "Toughness", "int": "Intellect", "wis": "Awareness",
              "cha": "Presence"}
STAT_HELP = {"str": "hitting hard, forcing, lifting", "dex": "dodging, sneaking, escaping, aiming",
             "con": "how much punishment you can take (HP)", "int": "magic, knowledge, figuring things out",
             "wis": "noticing hidden things, reading people", "cha": "persuading, bluffing, leading"}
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


def check(rng, actor, stat, difficulty, bonus=0):
    """d20 + stat mod + proficiency (+ skill bonus) vs a DC. Nat 1 always fails. Nat 20 always
    succeeds, except on 'impossible' tasks."""
    dc = DC_TABLE[difficulty]
    m = mod(actor["stats"][stat])
    prof = proficiency(actor["level"])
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
    line = (f"{stat.upper()} check ({difficulty}, DC {dc}, {odds}% chance): "
            f"d20({roll}) {m:+d} STAT {prof:+d} PROF" + (f" {bonus:+d} SKILL" if bonus else "") + f" = {total} -> {tag}")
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
