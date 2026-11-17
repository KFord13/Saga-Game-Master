"""What the model is told: the instructions and the JSON shapes it must answer in."""

from .. import dice
from .base import TIME_COST


KINDS = list(TIME_COST) + ["unclear"]


# Kinds where one bare word can be the whole action ("north", "rest", "defend"). Any other kind needs a verb.
STANDALONE = ("travel", "look", "search", "rest", "defend", "quest", "evolve", "insight", "unclear")


# No free-text field: the director used to write a whole story into a "summary" that nothing read, which was
# most of the time spent reading the action, and a tenth of the reads ran out of tokens (Phase 1 playtest).
ACTION_SCHEMA = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": KINDS},
        "target": {"type": "string"},
        "item": {"type": "string"},
        "stat": {"type": "string", "enum": dice.STATS},
        "difficulty": {"type": "string", "enum": list(dice.DC_TABLE)},
        "destination": {"type": "string"},
        "skill": {"type": "string"},
        "new_name": {"type": "string"},
    },
    "required": ["kind", "target", "item", "stat", "difficulty", "destination", "skill", "new_name"],
}
PARSER_PROMPT = """You turn a player's text into ONE action for a text RPG engine. The text is only an ATTEMPT.
kind:
 attack = try to harm a person or creature
 check = a risky or uncertain act that is not combat (sneak, climb, persuade, use a power)
 talk = speak with a person or creature
 help = assist or do a favor for a person present (target: who)
 travel = go somewhere (one of the exits, or a named place)
 rest = sleep or wait for hours
 search = look carefully for hidden things
 look = look around or examine the surroundings
 take = pick up an item   drop = put an item down   use = use or consume an item the player holds
 quest = ask for work, a job or a quest
 buy = buy an item from the trader here   sell = sell an item the player holds to the trader here
 equip = wield a weapon or put on armor the player holds (item: which)   unequip = put it away again
 defend = guard, block, parry, dodge or brace against an attack instead of attacking
 evolve = accept an evolution or an awakening (target: what to become, if named)
 name = give a name to a person or creature present (target: who; new_name: the name given)
 be_named = ask a person present to give the player character a name (target: who)
 recruit = ask someone present to join the player and travel with them   dismiss = send a companion away (target: who)
 insight = ask one of the character's own skills a question (speaking to a skill counts), or ask to analyze or identify someone or something (target: what it is about)
 other = a harmless act that fits nothing else
 unclear = a fragment or bare noun with no clear intent, a question about the game, or anything you cannot turn into one action (a question to one of the character's own skills is insight, not unclear)
Examples: "sword" -> unclear | "north" -> travel, destination "north" | "i look around" -> look | "grab the knife" -> take, item "knife" | "ask the guard about the road" -> talk, target "guard" | "i punch the wolf" -> attack, target "wolf" | "i raise my shield" -> defend | "draw my sword" -> equip, item "sword" | "i buy a potion" -> buy, item "potion" | "analyze the wolf" -> insight, target "wolf" | "come with me, Gobta" -> recruit, target "Gobta" | "i become a god" -> other, difficulty impossible | "I evolve into a Hobgoblin" -> evolve, target "Hobgoblin" | "I begin the Harvest Festival" -> evolve, target "True Demon Lord" | "I name the goblin Gobzo" -> name, target "goblin", new_name "Gobzo" | "Rimuru, will you name me?" -> be_named, target "Rimuru"
target: the person or creature involved, copied from the PRESENT list when possible, else "none". item: the object involved, copied from ITEMS, the trader's wares or INVENTORY when possible, else "none".
skill: the named skill or power the player uses or speaks to, written as the player wrote it (even one the character does not have), else "none".
new_name: for name, the name the player gives, else "none".
difficulty: how hard this is for THIS character. If they lack the powers or skills, use very_hard or impossible.
Reply with JSON only.

CHARACTER: {sheet}
{scene}
INVENTORY: {inventory}"""
NARRATOR_PROMPT = """You are the narrator of an anime text adventure. You describe; you never decide.
RULES:
- Second person, present tense, one or two short paragraphs.
- The ENGINE RESULT is binding. Narrate exactly what it says and nothing more.
- Describe ONLY things listed under SCENE, INVENTORY, CARDS and RECENT FACTS. Do not invent characters, creatures, objects, places, discoveries, rewards, quests, injuries, sounds that signal events, or arrivals.
- Do not let time pass or move the story forward. No new scene, no cliffhanger, no sudden event.
- If the engine result is only looking around or a refusal, describe what the character perceives from the SCENE facts. Nothing new happens.
- Never mention items that are not listed. Never reveal anything hidden.
- CARDS are background lore, not presence. Only people and creatures listed under SCENE are physically here.
- Characters may speak only about facts in CARDS or SCENE. They never offer quests, items, rewards or training unless the engine result says so.
- Never write the player's thoughts, decisions, feelings or extra actions. End on the moment right after the attempt.
- Address the player character as "you". Never call them by name in the narration (other characters may say it aloud).
- Spoken words go in double quotes. Never write words for the player character: the game writes what they say (PLAYER SAID).
- People present speak and act the way their CARDS describe them (personality, manner of speech, loyalties).
- People treat the player the way PEOPLE HERE says they feel. Someone who has never met the player does not know them."""
NAME_SCHEMA = {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}
NAME_PROMPT = """You are {namer}, a character in {world}. About you: {card}
A nameless {kind} has earned your trust, and you are giving them a name. In this world a name carries power and binds the named one to you.
Choose the name you would give: one new given name, one or two words, letters only. Not your own name, not the name of anyone famous in this world, not a title and not an ordinary word.
Reply with JSON only."""
THOUGHT_PROMPT = """You write the private thought of one character in an anime text adventure.
Write ONE short sentence, at most 20 words: what {who} privately thinks right now about the player or about what just happened.
- It fits how they feel: {who} {feeling}.
- First person ("I", "me"), present tense, in their own voice. Never their own name, never "he" or "she" about themselves. No quotation marks, no name tag, nothing else.
- The form (not the content): This stranger fights far better than I expected. / I hope they do not notice my hands shaking.
- Use only the facts below. No plans, secrets, hidden things, and no new people, places, objects or events.

WHO THEY ARE: {card}
THE PLAYER: {player}
WHAT JUST HAPPENED: {result}"""
QUEST_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"}, "giver": {"type": "string"}, "summary": {"type": "string"},
        "goal_type": {"type": "string", "enum": ["kill", "obtain", "talk"]},
        "goal_target": {"type": "string"}, "reward_xp": {"type": "integer"},
    },
    "required": ["title", "giver", "summary", "goal_type", "goal_target", "reward_xp"],
}
QUEST_PROMPT = """Write one small job for a text adventure.
The job is posted at: {place}. It sends the player to: {dest}.
Destination description: {desc}
World: {world}
goal_type: kill (a hostile creature or bandit at the destination), obtain (an object to retrieve there) or talk (find and speak to a person there).
goal_target: a generic unnamed noun phrase, never a proper name (for example "a bandit lookout", "a lost ledger", "a stranded merchant").
giver: a generic unnamed person (for example "a guild clerk").
summary: one or two sentences under 200 characters. reward_xp: a whole number from 10 to 60.
Reply with JSON only."""
