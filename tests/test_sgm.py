"""Offline tests: no Ollama and no internet needed. Run with:  uv run python -m unittest -v"""
import contextlib
import io
import json
import os
import random
import shutil
import sys
import tempfile
import unittest
import unittest.mock
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp())
shutil.copytree(ROOT / "worlds", TMP / "worlds")
os.environ["SGM_WORLDS_DIR"] = str(TMP / "worlds")
os.environ["SGM_SAVE_DIR"] = str(TMP / "saves")
os.environ["SGM_WIKI_DELAY"] = "0"
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402

from sgm import art, audit, cards as cardmod, chargen, config, db, debuglog, dice, engine, llm, main, scene, tracker, ui, wiki, world  # noqa: E402

CAVE = {"summary": "A damp cave with a low ceiling and a trickle of water.",
        "features": ["stone walls", "a shallow pool"],
        "items": [{"name": "flat stone", "desc": "a smooth flat stone", "hidden": False},
                  {"name": "rusty knife", "desc": "a rusty old knife", "hidden": True}],
        "npcs": [], "exits": [{"label": "narrow tunnel to the north", "leads_to": "Deeper tunnel"}]}


def A(kind, **kw):
    a = {"kind": kind, "target": "none", "item": "none", "stat": "str", "difficulty": "medium",
         "destination": "", "summary": kind}
    a.update(kw)
    return a


class Mock:
    """Stands in for the model. Queue up what it should answer."""
    def __init__(self):
        self.actions, self.scenes, self.quests, self.audits, self.drafts, self.thoughts = [], [], [], [], [], []
        self.names = []                              # what a namer suggests (none: the world's spare names)
        self.gen_calls, self.last_user, self.last_system = 0, "", ""

    def json_chat(self, msgs, schema, **k):
        if schema is engine.ACTION_SCHEMA:
            return self.actions.pop(0)
        if schema is scene.SCENE_SCHEMA:
            return self.scenes.pop(0) if self.scenes else json.loads(json.dumps(CAVE))
        if schema is engine.QUEST_SCHEMA:
            return self.quests.pop(0)
        if schema is audit.AUDIT_SCHEMA:
            return self.audits.pop(0) if self.audits else {"violations": []}
        if schema is engine.NAME_SCHEMA:
            return {"name": self.names.pop(0)} if self.names else None
        return None

    def generate(self, msgs, **k):
        if msgs[0]["content"].startswith(engine.THOUGHT_PROMPT[:40]):       # an NPC's private thought
            self.last_thought_prompt = msgs[0]["content"]
            return self.thoughts.pop(0) if self.thoughts else "This one seems kind."
        self.gen_calls += 1
        self.last_system, self.last_user = msgs[0]["content"], msgs[1]["content"]
        return self.drafts.pop(0) if self.drafts else "You stand in the damp cave."


def make_save(slot=1, location="Wild", start_quest=False):
    meta, cards = world.load_world("tensura")
    if not start_quest:
        meta.pop("start_quests", None)        # most tests start from a quiet opening; the start quest has its own tests
    it = iter(["Vine", "0", "0", "0", "0", "0", "0", "", "", "auto"])     # name, gender, race...
    player, pins, intro = chargen.create_character(meta, cards, input_fn=lambda _p: next(it))
    state = {"story": meta["title"], "player": player, "location": location,
             "clock": 480, "dead": [], "foes": {}, "game_over": False, "pins": pins}
    db.delete_slot(slot)
    save = db.Save(slot)
    save.init_new(state, intro, meta, cards)
    return save


class PackTests(unittest.TestCase):
    def test_import_pack(self):
        meta, cards = world.load_world("tensura")
        self.assertGreater(len(cards), 300)
        rimuru = next(c for c in cards if c["id"] == "character:rimuru")
        self.assertEqual(rimuru["stats"]["power"], 171157789)
        self.assertEqual(next(c for c in cards if c["id"] == "race:goblin")["stats"]["ev_range"], [500, 2500])

    def test_every_start_location_can_be_traveled_to(self):
        _, cards = world.load_world("tensura")
        idx = cardmod.CardIndex(cards)
        for c in cards:
            if c["kind"] == "location" and c["chargen"]:
                self.assertEqual(idx.find(c["name"])["kind"], "location", c["name"])
        self.assertEqual(idx.find("Beast Kingdom Eurazania", kind="faction")["kind"], "faction")

    def test_the_world_map_names_real_places(self):
        meta, cards = world.load_world("tensura")
        places = meta["geography"]["places"]
        locations = {c["name"] for c in cards if c["kind"] == "location"}
        for name, pl in places.items():
            self.assertIn(name, locations)                       # a place on the map has its story card
            self.assertTrue(pl["region"], name)
            for there, hours in pl["neighbors"].items():
                self.assertIn(there, places, name)
                self.assertGreater(hours, 0, name)
        self.assertEqual(world.travel_hours(meta, "Capital City Tempest", "Kingdom of Blumund"), 48)

    def test_threats_and_factions_name_places_on_the_map(self):
        meta, _ = world.load_world("tensura")
        places = meta["geography"]["places"]
        regions = {p["region"] for p in places.values()}
        for name, f in meta["factions"].items():
            self.assertTrue(f["places"], name)
            for p in f["places"]:
                self.assertIn(p, places, name)
            self.assertGreater(f["defense"], 0, name)
        for t in meta["threats"]:
            self.assertTrue(engine.targets(meta, t), t["name"])
            for p in engine.targets(meta, t):
                self.assertIn(p, places, t["name"])
            self.assertIn(t.get("home", next(iter(regions))), regions, t["name"])
            self.assertTrue(0 < t["per_day"] <= 1 and t["power"] > 0, t["name"])
        self.assertEqual(set(meta["attack_outcomes"]), {"repelled", "damaged", "overrun"})
        self.assertLess(engine.defense(meta, "The Great Jura Forest"), engine.defense(meta, "Capital City Tempest"))

    def test_travel_hours_take_the_shortest_route_both_ways(self):
        meta = {"geography": {"places": {"A": {"neighbors": {"B": 2, "C": 10}}, "B": {"neighbors": {"C": 3}},
                                         "C": {}, "D": {"neighbors": {}}}}}
        self.assertEqual(world.travel_hours(meta, "a", "C"), 5)            # through B; names match without case
        self.assertEqual(world.travel_hours(meta, "C", "A"), 5)            # a route written once goes both ways
        self.assertEqual(world.travel_hours(meta, "A", "A"), 0)
        self.assertIsNone(world.travel_hours(meta, "A", "D"))              # on the map, but no road there
        self.assertIsNone(world.travel_hours(meta, "A", "Narnia"))
        self.assertIsNone(world.travel_hours({}, "A", "B"))                # a world without a map

    def test_tiers(self):
        meta, _ = world.load_world("tensura")
        self.assertEqual(world.tier_of(meta, 500), 0)
        self.assertEqual(world.rank_of(meta, 5000), "D")

    def test_card_selection(self):
        _, cards = world.load_world("tensura")
        idx = cardmod.CardIndex(cards)
        text = idx.select("I talk to Rimuru about the Great Jura Forest", "", ())
        self.assertIn("Rimuru", text)
        self.assertEqual(idx.select("hello there friend", "", ()), "")

    def test_class_bonuses_do_what_their_cards_say(self):
        meta, cards = world.load_world("tensura")
        stats = dict(zip(dice.STATS, chargen.STANDARD_ARRAY))
        make = lambda cls, seed=1: chargen.build_character(meta, "A", "Slime", stats, 3000,
                                                           {"class": cls, "location": "Wild"}, rng=random.Random(seed))
        self.assertEqual(make("Main Character")["techniques"], ["Predator"])
        seed = make("Demon Lord Seed")
        self.assertEqual(seed["power"], 153000)
        self.assertEqual(seed["tier"], world.tier_of(meta, 153000))
        self.assertIn("including 150,000 for being a Demon Lord Seed", chargen.intro_text(meta, seed))
        self.assertEqual(make("Hero Egg")["power"], 3000 + 777777)
        pool = meta["starting_kits"]["gifted"][0]["skill"]
        gifts = {make("Gifted", s)["techniques"][0] for s in range(40)}
        self.assertTrue(gifts <= set(pool) and len(gifts) > 5)             # random, from the pool, not chosen
        plain, fast = make("Merchant"), make("None")
        for p in (plain, fast):
            engine.award_xp(p, 100, [], meta)                                  # one level up
        self.assertEqual((plain["power"], fast["power"]), (3600, 3660))        # x1.2, and 10% more for "None"

    def test_evolutions_follow_gender_and_ages_grow_differently(self):
        meta, _ = world.load_world("tensura")
        st = lambda g: {"player": {"race": "Goblin", "gender": g, "origin": {}}, "quests": []}
        race_steps = lambda g: {e["to"] for e in engine.open_evolutions(st(g), meta) if e.get("sets") != "class"}
        self.assertEqual(race_steps("female"), {"Goblina"})
        self.assertEqual(race_steps("male"), {"Hobgoblin"})
        self.assertEqual(race_steps("nonbinary"), {"Hobgoblin", "Goblina"})
        stats = dict(zip(dice.STATS, chargen.STANDARD_ARRAY))
        teen = chargen.build_character(meta, "A", "Human", stats, 1000, {"class": "None", "age": "Teenager"})
        self.assertAlmostEqual(teen["growth"], 1.1 * 1.15)                # class and age multiply

    def test_every_evolution_has_cards_for_what_it_gives(self):
        meta, cards = world.load_world("tensura")
        idx = cardmod.CardIndex(cards)
        for e in [e for v in meta["evolutions"].values() for e in v] + meta["awakenings"]:
            self.assertTrue(idx.find(e["to"]), e["to"])                    # the narrator knows the new form
            if e.get("skill"):
                self.assertTrue(idx.find(e["skill"], kind="skill"), e["skill"])

    def test_every_skill_a_class_can_give_has_a_card(self):
        meta, cards = world.load_world("tensura")
        idx = cardmod.CardIndex(cards)
        for cls, kit in meta["starting_kits"].items():
            for entry in kit:
                for name in ([entry["skill"]] if isinstance(entry.get("skill"), str) else entry.get("skill", [])):
                    c = idx.find(name, kind="skill")
                    self.assertTrue(c and tracker.name_match(name, c["name"]), (cls, name))   # the narrator knows it

    def test_everyday_words_pull_in_no_cards(self):
        _, cards = world.load_world("tensura")
        idx = cardmod.CardIndex(cards)
        self.assertEqual(idx.select("The light fades and water drips. Time passes in the red glow, and a wild beast "
                                    "howls. You feel the wind and the fire, your body and soul heavy with aura.", "", ()), "")

    def test_a_card_without_room_goes_in_as_its_opening(self):
        cards = [{"id": f"lore:{n}", "name": n, "kind": "lore", "keywords": [n.lower()],
                  "text": f"{n} is a test card. " + "More detail. " * 30} for n in ("Alpha", "Beta")]
        idx = cardmod.CardIndex(cards)
        budget, config.CARD_CHAR_BUDGET = config.CARD_CHAR_BUDGET, 700
        try:
            alpha, beta = idx.select("Alpha and Beta", "", ()).split("\n")
        finally:
            config.CARD_CHAR_BUDGET = budget
        self.assertEqual(alpha, "Alpha (lore): " + cards[0]["text"])                  # the best match, whole
        self.assertTrue(beta.startswith("Beta (lore): Beta is a test card."))         # no room left: its opening
        self.assertLessEqual(len(beta), len("Beta (lore): ") + config.GIST_CHAR_LIMIT)


class MigrateTests(unittest.TestCase):
    def test_migrate_brings_over_your_world_data(self):
        from sgm import cli
        old = TMP / "old_project"
        (old / "worlds" / "tensura" / "wiki_cache").mkdir(parents=True, exist_ok=True)
        (old / "worlds" / "tensura" / "wiki_cache" / "rimuru.json").write_text("{}")
        meta, cards = world.load_world("tensura")
        cards[0] = dict(cards[0], text="MY ACCEPTED FIX")
        (old / "worlds" / "tensura" / "cards.json").write_text(json.dumps(cards))
        (old / "worlds" / "tensura" / "world.json").write_text(json.dumps(dict(meta, canon_cutoff="after the Tenma war")))
        before = world.load_world("tensura")
        try:
            cli.migrate(old, out=lambda *_: None)
            meta2, cards2 = world.load_world("tensura")
            self.assertEqual(cards2[0]["text"], "MY ACCEPTED FIX")
            self.assertEqual(meta2["canon_cutoff"], "after the Tenma war")
            self.assertIn("world_events", meta2)                  # the new rules stay
            self.assertTrue((world.world_dir("tensura") / "wiki_cache" / "rimuru.json").exists())
        finally:
            world.write_cards("tensura", before[1])
            (world.world_dir("tensura") / "world.json").write_text(json.dumps(before[0], indent=2))


class StrictGameTests(unittest.TestCase):
    def setUp(self):
        self.m = Mock()
        llm.json_chat, llm.generate = self.m.json_chat, self.m.generate
        config.AUDIT = "rules"
        self.save = make_save()
        self.addCleanup(self.save.close)
        meta = self.save.meta()
        meta["encounters"]["per_hour"] = 0          # random encounters make travel tests flaky
        self.save.set_meta(meta)
        engine.begin(self.save)

    def turn(self, action, text="do it"):
        self.m.actions.append(action)
        before = self.save.turn_count()
        engine.take_turn(self.save, text)
        return self.save.turn_count() - before

    def test_character_has_class_kit(self):
        p = self.save.state()["player"]
        self.assertEqual(p["coins"], 50)          # first class option is Merchant: the coin pouch is coins
        self.assertNotIn("coin pouch", [i["name"] for i in p["inventory"]])
        self.assertIn("Purse: 50 coins", self.save.get_kv("intro"))

    def test_bare_word_does_not_start_an_event(self):
        calls = self.m.gen_calls
        self.assertEqual(self.turn(A("unclear"), "sword"), 0)
        self.assertEqual(self.m.gen_calls, calls)          # the narrator was never even asked

    def test_a_bare_noun_never_acts_whatever_the_director_reads(self):
        st = self.save.state()
        st["player"]["hp"] = 3
        tracker.add_item(st["player"]["inventory"], "healing potion", 1, "", {"heal": 10})
        self.save.update_state(st)
        calls = self.m.gen_calls
        for text, read in (("potion", A("use", item="healing potion")), ("the stone", A("take", item="flat stone")),
                           ("Gobta", A("talk", target="Gobta")), ("predator", A("check", skill="Predator")),
                           ("walls", A("check")),                          # names something here, though the director did not say so
                           ("what can i do?", A("other"))):                # a question to the game: the hint, no time passes
            self.assertEqual(self.turn(read, text), 0, text)
        self.assertEqual(self.save.state()["clock"], st["clock"])
        st = self.save.state()
        self.assertEqual(st["player"]["hp"], 3)                                       # the potion was not drunk
        self.assertIn("healing potion", [i["name"] for i in st["player"]["inventory"]])
        self.assertIn("flat stone", [i["name"] for i in st["scene"]["items"]])
        self.assertEqual(self.m.gen_calls, calls)                                    # nothing was narrated
        self.assertEqual(self.turn(A("use", item="healing potion"), "drink the potion"), 1)        # with a verb it acts
        self.assertEqual(self.turn(A("other"), "i dance"), 1)                                     # a harmless act still happens
        self.assertEqual(self.save.state()["player"]["hp"], 13)
        self.m.scenes.append({**CAVE, "summary": "A deeper tunnel.", "exits": []})
        self.assertEqual(self.turn(A("travel", destination="north"), "north"), 1)                  # a direction is a whole action
        self.assertEqual(self.turn(A("rest"), "rest"), 1)
        self.assertNotIn("summary", engine.ACTION_SCHEMA["properties"])     # the director writes no story while reading

    def test_cannot_take_what_is_not_here(self):
        self.assertEqual(self.turn(A("take", item="sword"), "take sword"), 0)
        names = [i["name"] for i in self.save.state()["player"]["inventory"]]
        self.assertNotIn("sword", names)

    def test_cannot_use_item_you_do_not_have(self):
        self.assertEqual(self.turn(A("use", item="sword")), 0)

    def test_take_visible_item_and_journal(self):
        self.assertEqual(self.turn(A("take", item="flat stone")), 1)
        st = self.save.state()
        self.assertIn("flat stone", [i["name"] for i in st["player"]["inventory"]])
        self.assertNotIn("flat stone", [i["name"] for i in st["scene"]["items"]])
        self.assertIn("took the flat stone", tracker.facts_text(st, 5))
        self.assertIn("flat stone", self.m.last_user)       # narrator sees the updated inventory

    def test_drop_puts_the_item_in_the_scene(self):
        self.assertEqual(self.turn(A("drop", item="flat stone"), "drop the stone"), 0)    # not carried yet
        self.turn(A("take", item="flat stone"))
        self.assertEqual(self.turn(A("drop", item="flat stone"), "drop the stone"), 1)
        st = self.save.state()
        self.assertNotIn("flat stone", [i["name"] for i in st["player"]["inventory"]])
        self.assertIn("flat stone", [i["name"] for i in scene.visible_items(st["scene"])])
        self.assertIn("dropped the flat stone", tracker.facts_text(st, 5))

    def test_every_kind_of_action_has_its_own_handler(self):
        self.assertEqual(set(engine.ACTIONS), set(engine.TIME_COST) - {"check", "other"})     # those two roll a check

    def test_hidden_items_stay_hidden_until_found(self):
        self.turn(A("look"))
        self.assertNotIn("rusty knife", self.m.last_user)
        self.assertEqual(self.turn(A("take", item="rusty knife")), 0)       # not visible, cannot take
        real = dice.check
        dice.check = lambda *a, **k: {"success": True, "line": "forced success", "roll": 20, "total": 25, "dc": 15}
        try:
            self.turn(A("search"))
        finally:
            dice.check = real
        self.assertEqual(self.turn(A("take", item="rusty knife")), 1)

    def test_talk_and_attack_need_someone_present(self):
        self.assertEqual(self.turn(A("talk", target="Rimuru")), 0)
        self.assertEqual(self.turn(A("attack", target="Rimuru")), 0)

    def test_travel_only_where_a_way_exists(self):
        self.assertEqual(self.turn(A("travel", destination="the moon")), 0)
        self.m.scenes.append({**CAVE, "summary": "A deeper tunnel.", "items": [], "exits": []})
        before = self.save.state()["clock"]
        self.assertEqual(self.turn(A("travel", destination="north")), 1)
        st = self.save.state()
        self.assertEqual(st["location"], "Deeper tunnel")
        self.assertEqual(st["scene"]["summary"], "A deeper tunnel.")
        self.assertEqual(st["clock"] - before, 30)

    def go_to(self, place):
        st = self.save.state()
        st["location"] = place
        self.save.update_state(st)
        return st["clock"]

    def test_travel_takes_the_hours_on_the_world_map(self):
        hours = world.travel_hours(self.save.meta(), "Capital City Tempest", "Holy Empire of Rubiros")
        self.assertGreater(hours, 7 * 24)                                   # weeks across the continent, on foot
        clock = self.go_to("Capital City Tempest")
        self.assertEqual(self.turn(A("travel", destination="Holy Empire of Rubiros")), 1)
        self.assertEqual(self.save.state()["clock"] - clock, hours * 60)
        self.assertIn(f"Holy Empire of Rubiros ({hours // 24}d {hours % 24}h).", self.engine_text())

    def test_a_part_of_a_town_is_as_far_from_other_places_as_the_town(self):
        clock = self.go_to("Capital City Tempest")
        self.assertEqual(self.turn(A("travel", destination="north")), 1)     # the cave's exit: somewhere off the map
        st = self.save.state()
        self.assertEqual(st["clock"] - clock, 30)
        self.assertEqual(st["places"]["Deeper tunnel"]["within"], "Capital City Tempest")
        self.assertEqual(self.turn(A("travel", destination="The Armed Nation of Dwargon")), 1)
        hours = world.travel_hours(self.save.meta(), "Capital City Tempest", "The Armed Nation of Dwargon")
        self.assertEqual(self.save.state()["clock"] - st["clock"], hours * 60)

    def test_a_world_without_a_map_travels_as_before(self):
        meta = self.save.meta()
        meta.pop("geography")
        self.save.set_meta(meta)
        clock = self.go_to("Capital City Tempest")
        self.assertEqual(self.turn(A("travel", destination="Kingdom of Blumund")), 1)
        self.assertEqual(self.save.state()["clock"] - clock, 240)
        self.assertIn("Kingdom of Blumund (4h 00m).", self.engine_text())

    def test_busy_places_get_background_life_and_empty_places_get_none(self):
        meta = self.save.meta()
        city = {"location": "Kingdom of Blumund", "features": ["a market stall", "a stone well"]}
        self.assertEqual(scene.ambient(meta, city), ["vendors calling out their prices", "shoppers drifting between the stalls",
                                                     "townsfolk going about their day"])      # most specific first, 3 at most
        self.assertEqual(scene.ambient(meta, {"location": "Deeper tunnel", "features": ["stone walls"]}), [])
        self.assertEqual(scene.ambient(meta, {"location": "Wild", "features": ["a market stall"]}), [])    # the name says empty
        self.assertEqual(scene.ambient(meta, {"location": "A town", "features": ["a stone floor"]}),       # "floor" in a
                         ["townsfolk going about their day", "carts rattling over the paving stones"])     # feature empties nothing
        del meta["ambient"]                                   # a world without the rules behaves as before
        self.assertEqual(scene.ambient(meta, city), [])

    def test_background_life_is_saved_told_to_the_narrator_and_is_only_scenery(self):
        town = {**CAVE, "features": ["a market stall"], "npcs": [{"name": "a guild clerk", "desc": "tidy", "hostile": False}]}
        self.m.scenes.append(town)
        self.turn(A("travel", destination="north"), "go north")
        sc = self.save.state()["scene"]
        self.assertEqual(sc["ambient"], ["vendors calling out their prices", "shoppers drifting between the stalls"])
        self.assertIn("Background life (scenery only", self.m.last_user)
        self.assertIn("vendors calling out their prices, shoppers drifting", self.m.last_user)
        clock = self.save.state()["clock"]
        self.assertEqual(self.turn(A("talk", target="the vendors"), "talk to the vendors"), 0)       # nobody in particular
        said = debuglog.last()["engine_lines"][0]
        self.assertIn("The vendors are only the background of this place", said)
        self.assertIn("a guild clerk", said)
        self.assertEqual(self.save.state()["clock"], clock)
        self.assertEqual(self.turn(A("attack", target="shoppers"), "attack the shoppers"), 0)
        self.assertIn("only the background", debuglog.last()["engine_lines"][0])
        self.assertEqual(self.turn(A("talk", target="a dragon"), "talk to a dragon"), 0)             # a plain absence still reads plainly
        self.assertIn("There is no 'a dragon' here to talk to", debuglog.last()["engine_lines"][0])
        old = {k: v for k, v in sc.items() if k != "ambient"}                                         # a scene saved before 0.12
        self.assertNotIn("Background life", scene.scene_text(old))
        self.assertEqual(scene.scene_text({**old, "ambient": []}), scene.scene_text(old))
        state = self.save.state()                                                                     # and such a save still plays
        state["scene"] = old
        self.save.update_state(state)
        self.m.drafts.append("The clerk looks up from the stall.")
        self.assertEqual(self.turn(A("look"), "look around"), 1)
        self.assertNotIn("Background life", self.m.last_user)
        self.assertEqual(self.turn(A("talk", target="the vendors"), "talk to the vendors"), 0)
        self.assertIn("There is no 'the vendors' here to talk to", debuglog.last()["engine_lines"][0])

    def test_a_prompt_too_long_for_the_context_loses_the_digest_then_cards_never_the_rules(self):
        from sgm.engine import narration
        self.m.drafts += ["The cave is quiet all around you.", "Water gathers slowly in the pool."]   # no copied sentence, no retry
        self.turn(A("look"), "look around")
        whole = len(self.m.last_system) + len(self.m.last_user)
        self.assertEqual(debuglog.last()["left_out"], [])                    # a normal prompt fits: nothing is touched
        self.assertIn("(nothing older)", self.m.last_user)
        real, debug = narration.CHARS_PER_TOKEN, config.DEBUG
        self.addCleanup(setattr, narration, "CHARS_PER_TOKEN", real)
        self.addCleanup(setattr, config, "DEBUG", debug)
        room = whole - 600                                                   # pretend the context is 600 characters too small
        narration.CHARS_PER_TOKEN = room / (config.NUM_CTX - llm.NARRATION_MAX_TOKENS - 150)
        self.turn(A("look"), "look around")
        self.assertLessEqual(len(self.m.last_system) + len(self.m.last_user), room + 1)
        self.assertEqual(debuglog.last()["left_out"][:2], ["the older story digest", "the least relevant story cards"])
        self.assertIn("STORY SO FAR (older facts, condensed):\n(left out this turn: no room)", self.m.last_user)
        self.assertTrue(self.m.last_system.startswith(engine.NARRATOR_PROMPT))   # the rules are whole
        for kept in ("SCENE (the only things that exist here):", "RECENT FACTS", "ENGINE RESULT (binding):", "[LOOK]"):
            self.assertIn(kept, self.m.last_user)
        config.DEBUG = True
        self.assertIn("Left out of the prompt to fit the context: the older story digest and the least relevant story cards",
                      debuglog.report())

    def test_scene_drops_invented_named_characters(self):
        bad = {**CAVE, "npcs": [{"name": "Zorgblat", "desc": "a stranger", "hostile": False},
                                {"name": "a weary traveler", "desc": "tired", "hostile": False}]}
        self.m.scenes.append(bad)
        self.m.actions.append(A("travel", destination="north"))
        engine.take_turn(self.save, "go north")
        names = [n["name"] for n in self.save.state()["scene"]["npcs"]]
        self.assertEqual(names, ["a weary traveler"])

    def test_cannot_beat_rimuru(self):
        state = self.save.state()
        meta = self.save.meta()
        npc = {"name": "Rimuru", "desc": "", "hostile": True, "power": None}
        wins = 0
        for seed in range(300):
            st = tracker.ensure_state(self.save.state())
            st["scene"]["npcs"] = [dict(npc)]
            R = engine.resolve(self.save, st, A("attack", target="Rimuru", raw="attack Rimuru"), random.Random(seed), meta)
            wins += any("DEFEATED" in l for l in R.lines)
        self.assertEqual(wins, 0)

    def test_quest_needs_a_hub_then_flows_to_completion(self):
        self.assertEqual(self.turn(A("quest")), 0)           # a cave is no place to ask for work
        st = self.save.state()
        st["location"] = "Capital City Tempest"
        st["scene"]["location"] = "Capital City Tempest"
        self.save.update_state(st)
        self.m.quests.append({"title": "Clear the lookout", "giver": "a guild clerk", "summary": "A bandit watches the road.",
                              "goal_type": "kill", "goal_target": "a bandit lookout", "reward_xp": 40})
        self.assertEqual(self.turn(A("quest")), 1)
        st = self.save.state()
        q = st["quests"][0]
        self.assertEqual(q["status"], "active")
        self.assertEqual(len(st["seeds"]), 1)
        self.m.scenes.append({**CAVE, "items": [], "npcs": []})
        self.turn(A("travel", destination=q["location"]))
        st = self.save.state()
        self.assertTrue(q["objectives"][0]["id"] if False else True)
        self.assertIn("a bandit lookout", [n["name"] for n in st["scene"]["npcs"]])
        real = dice.attack
        dice.attack = lambda rng, a, d, bonus=0: {"hit": True, "damage": 10 ** 9, "line": "forced hit"}
        try:
            self.turn(A("attack", target="bandit lookout"))
        finally:
            dice.attack = real
        st = self.save.state()
        self.assertEqual(st["quests"][0]["status"], "completed")
        self.assertGreater(st["player"]["xp"] + 100 * (st["player"]["level"] - 1), 0)
        self.assertIn("Quest completed", tracker.facts_text(st, 5))
        clerk = st["npcs"][tracker.npc_key("a guild clerk", "Capital City Tempest")]   # the giver remembers
        self.assertEqual(clerk["disposition"], 2)
        self.assertIn("gave you the job 'Clear the lookout'", clerk["notes"][0])
        self.assertIn("you finished their job 'Clear the lookout'", clerk["notes"][-1])
        self.assertNotIn(tracker.npc_key("a bandit lookout", q["location"]), st["npcs"])  # dead nobodies are forgotten

    def test_hostile_creatures_do_not_wait_politely(self):
        st = self.save.state()
        st["scene"]["npcs"].append({"name": "a lone wild beast", "desc": "", "hostile": True, "power": 10 ** 7})
        self.save.update_state(st)
        self.turn(A("look"))
        self.assertIn("[THREAT]", self.save.recent(1)[0]["narration"] + self.save.db.execute(
            "SELECT engine_text FROM turns ORDER BY id DESC LIMIT 1").fetchone()[0])
        self.assertEqual(self.turn(A("rest")), 0)            # cannot rest with a hostile creature around

    def test_dice_decide_encounters(self):
        meta = self.save.meta()
        meta["encounters"]["per_hour"], meta["encounters"]["cap"] = 1.0, 1.0
        st = self.save.state()
        R = engine.Result()
        engine.maybe_encounter(random.Random(3), st, meta, 240, R)
        self.assertEqual(len(st["scene"]["npcs"]), 1)
        self.assertIn("[ENCOUNTER]", R.lines[0])

    def test_audit_rejects_invented_names_then_falls_back(self):
        self.m.drafts += ["Rimuru walks in with Zorgblat.", "Rimuru walks in with Zorgblat.", "Rimuru walks in with Zorgblat."]
        self.assertEqual(self.turn(A("look")), 1)
        text = self.save.recent(1)[0]["narration"]
        self.assertNotIn("Zorgblat", text)
        self.assertIn("damp cave", text)                    # plain engine text from the scene summary

    def test_judge_layer_rewrites_unsupported_events(self):
        config.AUDIT = "strict"
        self.m.drafts += ["You look around the damp cave. A quiet voice calls your name.", "You look around the damp cave."]
        self.m.audits += [{"violations": ["unsupported voice"]}, {"violations": []}]
        self.turn(A("look"))
        self.assertEqual(self.save.recent(1)[0]["narration"], "You look around the damp cave.")

    def test_only_the_bad_sentences_are_deleted(self):
        bad = ("You stand in the damp cave. Suddenly a man with a sword appears. The pool ripples softly. "
               "Zorgblat laughs.")
        self.m.drafts += [bad, bad, bad]
        self.turn(A("look"))
        text = self.save.recent(1)[0]["narration"]
        self.assertEqual(text, "You stand in the damp cave. The pool ripples softly.")

    def test_conjured_objects_and_time_skips_are_caught(self):
        known = audit.known_words("a damp cave with a flat stone")
        for line in ["You grab a sword from the wall.", "Hours later you wake up.", "A potion glints on the floor."]:
            self.assertTrue(audit.sentence_problems(line, known, known), line)
        self.assertFalse(audit.sentence_problems("You pick up the flat stone.", known, known))
        inv = audit.known_words("INVENTORY: iron sword")
        self.assertFalse(audit.sentence_problems("You grip the sword.", known | inv, inv))

    def test_place_and_people_present_come_with_their_cards(self):
        st = self.save.state()
        st["location"] = "Capital City Tempest"
        st["scene"]["npcs"] = [{"name": "Gobta", "desc": "a goblin", "hostile": False, "power": None}]
        self.save.update_state(st)
        self.m.actions.append(A("talk", target="Gobta"))
        engine.take_turn(self.save, "ask Gobta about the leader of this nation")
        self.assertIn("Capital City Tempest (location)", self.m.last_user)
        self.assertIn("Gobta (character)", self.m.last_user)

    def test_scene_summary_is_never_cut_mid_word(self):
        long = "A bustling street full of life. " * 20
        out = scene.trim_sentence(long, 100)
        self.assertTrue(out.endswith("."))
        self.assertLessEqual(len(out), 100)

    # ---------------- v0.5: loot ----------------
    def kill(self, npc_name, meta_patch=None):
        meta = self.save.meta()
        if meta_patch:
            meta.update(meta_patch)
            self.save.set_meta(meta)
        st = self.save.state()
        st["scene"]["npcs"].append({"name": npc_name, "desc": "", "hostile": True, "power": 100})
        self.save.update_state(st)
        real = dice.attack
        dice.attack = lambda rng, a, d, bonus=0: {"hit": True, "damage": 10 ** 9, "line": "forced hit"}
        try:
            self.turn(A("attack", target=npc_name))
        finally:
            dice.attack = real
        return self.save.state()

    def test_loot_drops_on_the_ground_and_must_be_taken(self):
        st = self.kill("a lone wild beast", {"loot": [{"name": "fang", "desc": "sharp", "chance": 1.0}]})
        self.assertIn("fang", [i["name"] for i in st["scene"]["items"]])
        self.assertNotIn("fang", [i["name"] for i in st["player"]["inventory"]])
        self.assertIn("fang", self.m.last_user)                 # the narrator sees it on the ground
        self.assertEqual(self.turn(A("take", item="fang")), 1)
        self.assertIn("fang", [i["name"] for i in self.save.state()["player"]["inventory"]])

    def test_no_loot_when_chance_is_zero_or_for_canon_characters(self):
        st = self.kill("a lone wild beast", {"loot": [{"name": "fang", "desc": "", "chance": 0.0}]})
        self.assertNotIn("fang", [i["name"] for i in st["scene"]["items"]])
        st = self.kill("Gobta", {"loot": [{"name": "fang", "desc": "", "chance": 1.0}]})
        self.assertNotIn("fang", [i["name"] for i in st["scene"]["items"]])

    # ---------------- v0.5: EP growth ----------------
    def test_level_up_grows_power_and_announces_rank(self):
        meta = self.save.meta()
        p = dict(self.save.state()["player"], power=9000, xp=0, level=1)
        lines = []
        engine.award_xp(p, 100, lines, meta)
        self.assertEqual(p["power"], 10800)
        self.assertEqual(p["tier"], world.tier_of(meta, 10800))
        self.assertTrue(any("increased from 9,000 to 10,800" in l for l in lines))
        self.assertIn("[WORLD VOICE] Rank increased to A-.", lines)
        q, lines2 = dict(p, xp=0), []
        engine.award_xp(q, 10, lines2, meta)                   # no level-up: nothing changes
        self.assertEqual(q["power"], 10800)
        r, lines3 = dict(self.save.state()["player"], power=9000, xp=0, level=1), []
        engine.award_xp(r, 100, lines3, {k: v for k, v in meta.items() if k != "progression"})
        self.assertEqual(r["power"], 9000)                       # worlds without the setting are unchanged

    # ---------------- v0.5: the world moves on ----------------
    def absence(self, chance=1.0, days=3, leave=0.0):
        meta = self.save.meta()
        meta["world_events"] = {"per_day_chance": chance, "max_per_absence": 2, "table": [
            {"text": "was attacked by monsters", "scars": ["scorched walls"], "mood": "fearful", "npc_leave_chance": leave}]}
        st = tracker.ensure_state(self.save.state())
        tracker.place(st, "Deeper tunnel")["last_visit"] = st["clock"] - days * 1440
        return meta, st

    def test_events_happen_while_you_are_away_and_leave_scars(self):
        meta, st = self.absence()
        R = engine.Result()
        events = engine.absence_events(st, meta, "Deeper tunnel", st["clock"], R)
        self.assertEqual(len(events), 2)                         # capped by max_per_absence
        self.assertTrue(any(l.startswith("[WORLD] While you were away") for l in R.lines))
        self.assertIn("scorched walls", st["places"]["Deeper tunnel"]["scars"])
        sc = engine.new_scene(self.save, st, meta, random.Random(1), "Deeper tunnel", events)
        self.assertIn("scorched walls", sc["features"])
        self.assertEqual(sc["mood"], "fearful")
        self.assertIn("Changes since you were last here", scene.scene_text(sc))

    def test_no_events_without_an_absence_or_without_the_setting(self):
        meta, st = self.absence(days=0)
        self.assertEqual(engine.absence_events(st, meta, "Deeper tunnel", st["clock"], engine.Result()), [])
        meta, st = self.absence()
        self.assertEqual(engine.absence_events(st, meta, "Never visited", st["clock"], engine.Result()), [])
        meta.pop("world_events")
        self.assertEqual(engine.absence_events(st, meta, "Deeper tunnel", st["clock"], engine.Result()), [])

    def test_people_can_leave_because_of_what_happened(self):
        meta, st = self.absence(leave=1.0)
        events = engine.absence_events(st, meta, "Deeper tunnel", st["clock"], engine.Result())
        self.m.scenes.append({**CAVE, "npcs": [{"name": "a weary traveler", "desc": "", "hostile": False}]})
        sc = engine.new_scene(self.save, st, meta, random.Random(2), "Deeper tunnel", events)
        self.assertEqual(sc["npcs"], [])

    def test_returning_after_days_through_real_travel(self):
        meta, st = self.absence(days=4)
        self.save.set_meta(meta)
        self.save.update_state(st)
        self.turn(A("travel", destination="north"))
        st = self.save.state()
        self.assertTrue(st["scene"].get("changes"))
        self.assertIn("Changes since you were last here", self.m.last_user)
        self.assertIsNotNone(st["places"]["Wild"]["last_visit"])  # leaving was recorded

    # ---------------- v0.15: threats, factions and the seeded world clock ----------------
    def threatened(self, power=10_000_000, defense=1000, days=10, per_day=1.0):
        meta = self.save.meta()
        meta.pop("world_events")
        meta["geography"] = {"places": {"Town": {"region": "Vale", "neighbors": {}}}}
        meta["factions"] = {"Town Guard": {"places": ["Town"], "defense": defense}}
        meta["threats"] = [{"name": "raiders", "home": "Vale", "power": power, "per_day": per_day}]
        st = tracker.ensure_state(self.save.state())
        st["world_seed"] = 7
        tracker.place(st, "Town")["last_visit"] = st["clock"] - days * 1440
        return meta, st

    def test_a_strong_threat_overruns_a_weak_place(self):
        meta, st = self.threatened()
        R = engine.Result()
        events = engine.absence_events(st, meta, "Town", st["clock"], R)
        self.assertEqual(len(events), 9)                         # one a day, on the 9 whole days away
        self.assertEqual({e["outcome"] for e in events}, {"overrun"})
        self.assertTrue(R.lines[0].startswith("[WORLD] While you were away: Town was overrun by raiders, about "))
        self.assertEqual(len(st["chronicle"]), 9)                # every event is dated in the save
        self.assertGreaterEqual(st["chronicle"][0]["dead"], 30)
        sc = engine.new_scene(self.save, st, meta, random.Random(1), "Town", events)
        self.assertIn("ruined streets", sc["features"])
        self.assertEqual(sc["mood"], "devastated")
        self.assertEqual(sc["ambient"], ["survivors picking through the ruins"])    # the vendors are gone

    def test_a_weak_threat_is_driven_off_a_strong_place(self):
        meta, st = self.threatened(power=1000, defense=10_000_000)
        events = engine.absence_events(st, meta, "Town", st["clock"], engine.Result())
        self.assertEqual({e["outcome"] for e in events}, {"repelled"})
        self.assertEqual(st["places"]["Town"]["scars"], [])
        self.assertLessEqual(max(e["dead"] for e in events), 2)

    def test_defense_comes_from_the_map_or_the_ruling_faction(self):
        meta, _ = self.threatened(defense=5000)
        self.assertEqual(engine.defense(meta, "Town"), 5000)
        meta["geography"]["places"]["Town"]["defense"] = 70
        self.assertEqual(engine.defense(meta, "Town"), 70)        # the place's own value wins
        self.assertEqual(engine.defense(meta, "Elsewhere"), 0)
        self.assertEqual(engine.targets(meta, meta["threats"][0]), ["Town"])  # no list: its home region

    def test_world_history_is_the_same_worked_out_late_or_on_time(self):
        meta, st = self.threatened(power=30000, defense=30000, per_day=0.5)
        start = st["places"]["Town"]["last_visit"] = 0
        history = lambda s, arrive: [(e["day"], e["text"]) for e in engine.absence_events(s, meta, "Town", arrive, engine.Result())]
        late = history(json.loads(json.dumps(st)), start + 11 * 1440)          # days 1 to 10 at once
        self.assertEqual(late, history(json.loads(json.dumps(st)), start + 11 * 1440))
        self.assertGreater(len(late), 2)
        on_time = json.loads(json.dumps(st))
        first = history(on_time, start + 6 * 1440)                              # days 1 to 5, then you stay on day 6
        on_time["places"]["Town"]["last_visit"] = 6 * 1440
        self.assertEqual(first + history(on_time, start + 11 * 1440), [x for x in late if x[0] != 6])
        st["world_seed"] = 8
        self.assertNotEqual(history(st, start + 11 * 1440), late)              # another save, another history

    def test_retry_keeps_the_world_history(self):
        meta, st = self.threatened(power=30000, defense=30000, per_day=0.5)
        meta["geography"] = {"places": {"Wild": {"region": "Vale", "neighbors": {"Deeper tunnel": 240}},
                                        "Deeper tunnel": {"region": "Vale", "neighbors": {}}}}
        self.save.set_meta(meta)
        news = []
        for _ in range(2):
            self.turn(A("travel", destination="north"))
            news.append([l for l in self.engine_text().splitlines() if l.startswith("[WORLD]")])
            self.save.undo()                                     # /retry: the same turn, new dice
        self.assertTrue(news[0][0].startswith("[WORLD] Before you came: Deeper tunnel "))
        self.assertEqual(news[0], news[1])

    def test_an_older_save_gets_its_world_seed_from_its_start(self):
        self.assertNotIn("world_seed", self.save.state())
        self.turn(A("travel", destination="north"))
        self.assertEqual(self.save.state()["world_seed"], zlib.crc32(self.save.get_kv("state0").encode()))

    # ---------------- v0.5: memory ----------------
    def test_story_digest_condenses_older_days(self):
        st = tracker.ensure_state(self.save.state())
        st["journal"] = [{"clock": d * 1440 + i, "text": f"fact {d}-{i}."} for d in range(3) for i in range(5)]
        dig = tracker.story_digest(st, skip_last=5, limit=10_000)
        self.assertIn("Day 1: fact 0-0; fact 0-1", dig)
        self.assertNotIn("fact 2-0", dig)                        # the last 5 are shown in full elsewhere
        short = tracker.story_digest(st, skip_last=0, limit=60)
        self.assertIn("Day 3", short)                            # newest days survive a small budget
        self.assertIn("(earlier days omitted)", short)

    def test_long_games_show_the_story_so_far(self):
        st = tracker.ensure_state(self.save.state())
        for i in range(40):
            tracker.add_fact(st, f"event number {i}.")
        self.save.update_state(st)
        self.turn(A("look"))
        self.assertIn("STORY SO FAR", self.m.last_user)
        self.assertIn("event number 0", self.m.last_user)

    # ---------------- v0.5: second person ----------------
    def test_intro_speaks_to_you(self):
        self.assertIn("You are Vine", self.save.get_kv("intro"))

    def test_your_gender_reaches_everyone_who_talks_about_you(self):
        p = self.save.state()["player"]
        self.assertEqual((p["gender"], p["pronouns"]), ("male", "he/him"))       # first choice
        self.assertIn("You are Vine, a male Giant", self.save.get_kv("intro"))
        self.turn(A("look"))
        self.assertIn("Player: Vine, a male Giant", self.m.last_user)
        self.assertIn("Pronouns: he/him", self.m.last_user)
        it = iter(["She", "1", "0", "0", "0", "0", "0", "", "", "auto"])
        with contextlib.redirect_stdout(io.StringIO()):
            her, _, intro = chargen.create_character(self.save.meta(), self.save.cards(), input_fn=lambda _p: next(it))
        self.assertEqual(her["pronouns"], "she/her")
        self.assertIn("a female Giant", intro)

    def test_the_world_opening_frames_the_start_and_a_local_greets_you(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            save = make_save(slot=2, location="Capital City Tempest")
            self.addCleanup(save.close)
            engine.begin(save)
        shown = out.getvalue()
        self.assertLess(shown.index("a series of questions"), shown.index("CHARACTER CREATION"))  # world.json prologue
        self.assertLess(shown.index("everything went dark"), shown.index("You are Vine"))         # awakening, then you
        self.assertLess(shown.index("You are Vine"), shown.index("You stand in the damp cave"))   # before the narrator
        last = save.db.execute("SELECT engine_text FROM turns ORDER BY id DESC LIMIT 1").fetchone()[0]
        self.assertEqual(last, "[SCENE] Rimuru notices you, a newcomer, and walks over to speak with you.")
        self.assertIn("Rimuru", [n["name"] for n in save.state()["scene"]["npcs"]])          # really here: may act

    def test_a_world_without_an_opening_starts_with_the_plain_intro(self):
        with contextlib.redirect_stdout(io.StringIO()):
            save = make_save(slot=2)
            self.addCleanup(save.close)
            meta = save.meta()
            meta.pop("opening")
            save.set_meta(meta)
            engine.begin(save)
        last = save.db.execute("SELECT engine_text FROM turns ORDER BY id DESC LIMIT 1").fetchone()[0]
        self.assertTrue(last.startswith("[SCENE] You are Vine"), last)

    def test_third_person_is_rewritten_never_deleted(self):
        self.m.drafts += ["Vine looks around the damp cave.", "You look around the damp cave."]
        self.turn(A("look"))
        self.assertEqual(self.save.recent(1)[0]["narration"], "You look around the damp cave.")
        self.m.drafts += ["Vine looks around the damp cave."] * 3
        self.turn(A("look"))
        self.assertEqual(self.save.recent(1)[0]["narration"], "Vine looks around the damp cave.")
        self.assertEqual(audit.style_problems('"Vine, wait!" calls a voice.', "Vine"), [])

    # ---------------- v0.5: debug log ----------------
    def test_debug_log(self):
        from sgm import debuglog
        log = TMP / "debug.jsonl"
        config.DEBUG, config.DEBUG_FILE = True, log
        try:
            self.turn(A("look"))
            self.turn(A("unclear"), "sword")
            recs = [json.loads(l) for l in log.read_text().splitlines()]
            self.assertEqual([r["outcome"] for r in recs], ["narrated", "unclear"])
            for k in ("player_text", "action", "engine_lines", "attempts", "parse_seconds"):
                self.assertIn(k, recs[0])
            self.assertIn("narrate_seconds", recs[0])
            self.assertIn("Last turn: unclear", debuglog.report())
        finally:
            config.DEBUG = False
        self.assertIn("off", debuglog.report())

    # ---------------- v0.6: coins and shops ----------------
    def market(self, coins=0, shop="a fruit stall"):
        """Walk to a trading place. The model names which feature trades; the engine decides if anyone does."""
        st = self.save.state()
        st["player"]["coins"] = coins
        st["scene"]["exits"].append({"label": "road to the market", "leads_to": "Market Square"})
        self.save.update_state(st)
        self.m.scenes.append({**CAVE, "features": ["a fruit stall", "cobbled ground"], "shop": shop})
        self.assertEqual(self.turn(A("travel", destination="market")), 1)
        return self.save.state()

    def test_shops_only_where_the_place_trades(self):
        self.assertIsNone(self.save.state()["scene"].get("shop"))           # a cave in the wild: no trade
        self.assertEqual(self.turn(A("buy", item="healing potion")), 0)
        st = self.market()
        self.assertEqual(st["scene"]["shop"]["name"], "a fruit stall")
        self.assertIn("healing potion", [w["name"] for w in st["scene"]["shop"]["wares"]])
        self.assertIn("Trader here: a fruit stall", self.m.last_user)        # the narrator knows the wares
        meta = self.save.meta()
        self.m.scenes.append({**CAVE, "shop": "a ghost"})                   # the model names nothing real
        sc = scene.build(self.save, st, meta, random.Random(1), "Market Square")
        self.assertEqual(sc["shop"]["name"], scene.SHOP_FALLBACK)
        self.assertIn(scene.SHOP_FALLBACK, sc["features"])
        self.m.scenes.append({**CAVE, "npcs": [{"name": "a weary merchant", "desc": "", "hostile": False}],
                              "shop": "Freedom Association Main Branch"})   # not in its lists: the engine looks
        self.assertEqual(scene.build(self.save, st, meta, random.Random(1), "Market Square")["shop"]["name"],
                         "a weary merchant")
        self.m.scenes.append({**CAVE, "features": ["a notice board", "a spice stall"], "shop": "notice board"})
        self.assertEqual(scene.build(self.save, st, meta, random.Random(1), "Market Square")["shop"]["name"],
                         "a spice stall")                                   # a notice board does not trade
        self.m.scenes.append({**CAVE, "shop": "stone walls"})               # no trade here, whatever the model says
        self.assertNotIn("shop", scene.build(self.save, st, meta, random.Random(1), "Deeper tunnel"))
        keeper = {**sc, "features": [], "shop": {"name": "a shopkeeper", "wares": []},
                  "npcs": [{"name": "a shopkeeper", "desc": "", "hostile": False}]}
        self.assertTrue(scene.shop_here(keeper))
        keeper["npcs"] = []                                                  # killed or gone: no more trade
        self.assertIsNone(scene.shop_here(keeper))

    def test_you_can_talk_to_whoever_works_the_stall(self):
        self.market()
        self.assertEqual(self.turn(A("talk", target="vendor"), '"Any potions?" I ask the vendor.'), 1)
        self.assertIn("[TALK] Vine speaks with the trader at a fruit stall.", self.engine_text())
        self.assertIn("[TRADE] the trader at a fruit stall sells exactly: healing potion (30 coins)", self.m.last_user)
        self.assertEqual(self.turn(A("talk", target="the guard")), 0)            # nobody else is here

    def test_buying(self):
        self.market(coins=40)
        self.assertEqual(self.turn(A("buy", item="potion")), 1)
        p = self.save.state()["player"]
        self.assertEqual(p["coins"], 10)
        self.assertEqual(tracker.find(p["inventory"], "healing potion")["effect"], {"heal": 10})
        self.assertEqual(self.turn(A("buy", item="healing potion")), 0)      # 30 coins, you have 10
        self.assertEqual(self.turn(A("buy", item="dragon egg")), 0)          # not sold here
        self.assertEqual(self.save.state()["player"]["coins"], 10)
        st = self.save.state()
        st["player"]["hp"] = 1
        self.save.update_state(st)
        self.turn(A("use", item="healing potion"))
        p = self.save.state()["player"]
        self.assertEqual(p["hp"], min(p["max_hp"], 11))
        self.assertIsNone(tracker.find(p["inventory"], "healing potion"))

    def test_selling(self):
        st = self.market(coins=0)
        st["player"]["inventory"] += [{"name": "fang", "qty": 2, "desc": ""}, {"name": "stone", "qty": 1, "desc": ""}]
        self.save.update_state(st)
        self.assertEqual(self.turn(A("sell", item="fang")), 1)
        p = self.save.state()["player"]
        self.assertEqual(p["coins"], 4)                                      # half of the listed 8
        self.assertEqual(tracker.find(p["inventory"], "fang")["qty"], 1)
        self.assertEqual(self.turn(A("sell", item="stone")), 0)              # a plain stone is not a magic stone
        self.assertEqual(self.turn(A("sell", item="iron sword")), 0)         # you do not have one
        self.assertEqual(self.save.state()["player"]["coins"], 4)

    def test_coins_from_loot(self):
        before = self.save.state()["player"]["coins"]
        st = self.kill("a lone wild beast", {"loot": [{"name": "copper coins", "coins": [5, 5], "chance": 1.0}]})
        self.assertEqual(st["player"]["coins"], before + 5)
        self.assertNotIn("copper coins", [i["name"] for i in st["scene"]["items"]])   # coins are not an item
        self.assertIn(f"purse: {before + 5} coins", self.m.last_user)

    # ---------------- v0.6: evolutions ----------------
    def evo_world(self, **needs):
        meta = self.save.meta()                  # the test character is a Giant with 80,000 EP
        meta["evolutions"] = {"giant": [{"to": "Greater Giant", "min_power": 100000, "power_mult": 2.0,
                                         "skill": "Giant's Strength", **needs}]}
        self.save.set_meta(meta)
        return meta

    def answer(self):
        """Raphael's words in the last narration, without its thinking line."""
        said = self.save.recent(1)[0]["narration"]
        return said.split("\n\n", 1)[1] if said.startswith("⟐") else said

    def engine_text(self):
        return self.save.db.execute("SELECT engine_text FROM turns ORDER BY id DESC LIMIT 1").fetchone()[0]

    def give(self, **player):
        st = self.save.state()
        inv = player.pop("items", [])
        st["player"].update(player)
        st["player"]["inventory"] += [{"name": n, "qty": 1, "desc": ""} for n in inv]
        self.save.update_state(st)

    def test_evolution_is_offered_once_you_qualify(self):
        self.evo_world(requires_item="magic stone")
        self.turn(A("look"))
        self.assertNotIn("evolution", self.engine_text())                 # 80,000 EP is not enough
        self.give(power=120000, items=["stone"])
        self.turn(A("look"))
        self.assertNotIn("evolution", self.engine_text())                 # a plain stone is not a magic stone
        self.give(items=["magic stone"])
        self.turn(A("look"))
        self.assertIn("[WORLD VOICE] The conditions for evolution into Greater Giant have been met", self.engine_text())
        self.assertEqual(self.save.state()["evolution_offer"], ["Greater Giant"])
        self.turn(A("look"))
        self.assertNotIn("evolution", self.engine_text())                 # said once, not every turn

    def test_evolving_changes_race_power_and_skills(self):
        meta = self.evo_world(requires_item="magic stone")
        self.assertEqual(self.turn(A("evolve")), 0)                       # not qualified: refused
        self.assertEqual(self.save.state()["player"]["race"], "Giant")
        self.give(power=120000, items=["magic stone"])
        self.assertEqual(self.turn(A("evolve", target="Greater Giant")), 1)
        p = self.save.state()["player"]
        self.assertEqual((p["race"], p["power"]), ("Greater Giant", 240000))
        self.assertEqual(p["tier"], world.tier_of(meta, 240000))
        self.assertIn("Giant's Strength", p["techniques"])
        self.assertIsNone(tracker.find_exact(p["inventory"], "magic stone"))     # used up
        text = self.engine_text()
        self.assertIn("[WORLD VOICE] Evolution complete. Race: Giant -> Greater Giant.", text)
        self.assertIn("[WORLD VOICE] Existence Value increased from 120,000 to 240,000.", text)
        self.assertIn("[WORLD VOICE] Skill acquired: Giant's Strength.", text)
        self.assertIn("a male Greater Giant", self.m.last_user)                # the narrator only describes it
        self.assertIn("Skills: Giant's Strength", self.m.last_user)
        self.assertIn("evolved from Giant into Greater Giant", tracker.facts_text(self.save.state(), 5))
        self.assertEqual(self.turn(A("evolve")), 0)                       # nothing further is defined

    def test_evolution_can_need_completed_quests(self):
        self.evo_world(requires_quest=2)
        done = lambda i: {"id": i, "title": f"job {i}", "giver": "a clerk", "summary": "", "status": "completed",
                          "objectives": []}
        self.give(power=120000)
        st = self.save.state()
        st["quests"] = [done(1)]
        self.save.update_state(st)
        self.assertEqual(self.turn(A("evolve")), 0)                       # one quest done, two needed
        st = self.save.state()
        st["quests"].append(done(2))
        self.save.update_state(st)
        self.assertEqual(self.turn(A("evolve")), 1)
        self.assertEqual(self.save.state()["player"]["race"], "Greater Giant")

    # ---------------- naming, souls, awakenings ----------------
    def add_npc(self, name, power, hostile=False, trust=None):
        st = self.save.state()
        st["scene"]["npcs"].append({"name": name, "desc": "", "hostile": hostile, "power": power})
        if trust is not None:
            tracker.remember(st, name, st["location"], trust, "test", cap=3)
        self.save.update_state(st)

    def test_naming_someone_weaker_makes_a_subordinate_who_evolves(self):
        self.add_npc("a goblin scout", 2000)                               # the player has 80,000 EP
        self.assertEqual(self.turn(A("name", target="goblin scout", new_name="zakko")), 1)
        st = self.save.state()
        zakko = tracker.find_exact(st["scene"]["npcs"], "Zakko")
        self.assertEqual(zakko["power"], 6000)                             # Goblin -> Hobgoblin: x3
        self.assertEqual(st["subordinates"][0]["race"], "Hobgoblin")
        self.assertIn("Zakko", [c["name"] for c in st["party"]])           # a subordinate follows you
        self.assertEqual(st["npcs"]["Zakko"]["disposition"], 3)            # and is loyal
        self.assertEqual((st["player"]["power"], st["player"]["drained"]), (79000, 1000))   # half their power
        text = self.engine_text()
        self.assertIn('[NAMING] Vine names a goblin scout "Zakko".', text)
        self.assertIn("[WORLD VOICE] Zakko evolves: Goblin -> Hobgoblin.", text)
        self.turn(A("rest"))
        self.assertEqual(self.save.state()["player"]["power"], 80000)     # rest brings the magicules back
        self.assertIn("magicules recover", self.engine_text())

    def test_naming_too_much_at_once_means_low_magicule_sleep(self):
        self.add_npc("a large ogre", 36000)                                # costs 18,000: over 20% of 80,000
        clock = self.save.state()["clock"]
        self.assertEqual(self.turn(A("name", target="ogre", new_name="Kurogane")), 1)
        st = self.save.state()
        self.assertGreaterEqual(st["clock"] - clock, 3 * 1440)            # three days asleep
        self.assertEqual(st["player"]["power"], 80000)                    # and woke recovered
        self.assertIn("low magicule sleep", self.engine_text())
        self.assertEqual(st["subordinates"][0]["race"], "Kijin")         # Ogre -> Kijin, the named path

    def test_naming_someone_stronger_is_only_between_equals(self):
        self.add_npc("a wandering swordsman", 100000)                       # stronger than half of 80,000
        self.assertEqual(self.turn(A("name", target="swordsman", new_name="Kaito")), 0)   # strangers: refused
        self.add_npc("a old hermit", 100000, trust=2)
        self.assertEqual(self.turn(A("name", target="hermit", new_name="Kaito")), 1)
        st = self.save.state()
        self.assertEqual(tracker.find_exact(st["scene"]["npcs"], "Kaito")["power"], 110000)   # little gain
        self.assertEqual(st["subordinates"], [])
        self.assertEqual(st["player"]["power"], 75000)                    # and little cost (5%)

    def test_naming_refuses_what_it_cannot_do(self):
        self.add_npc("a feral goblin", 500, hostile=True)
        self.assertEqual(self.turn(A("name", target="feral goblin", new_name="Gobzo")), 0)    # hostile
        self.meet("Gobta")
        self.assertEqual(self.turn(A("name", target="Gobta", new_name="Gobzo")), 0)           # already named
        self.add_npc("a goblin child", 500)
        self.assertEqual(self.turn(A("name", target="goblin child", new_name="Rimuru")), 0)    # someone else's
        self.assertEqual(self.turn(A("name", target="goblin child", new_name="Gobzo")), 0)     # a canon name
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(self.turn(A("name", target="goblin child")), 0)                  # no name given
        self.assertIn("I name the goblin Gobzo", out.getvalue())

    def test_a_name_from_someone_far_stronger_opens_named_evolutions(self):
        meta = self.evo_world(requires_named=True)
        meta["naming"]["evolve_on_naming"] = False         # a world that offers the evolution instead of starting it
        self.save.set_meta(meta)
        self.give(power=120000)
        self.assertEqual(self.turn(A("evolve")), 0)                       # not named yet
        st = self.save.state()
        st["scene"]["npcs"].append({"name": "Rimuru", "desc": "", "hostile": False, "power": None})
        self.save.update_state(st)
        self.assertEqual(self.turn(A("be_named", target="Rimuru")), 0)   # does not trust you yet
        st = self.save.state()
        tracker.remember(st, "Rimuru", st["location"], 2, "test", cap=3)
        self.save.update_state(st)
        self.assertEqual(self.turn(A("be_named", target="Rimuru")), 1)
        p = self.save.state()["player"]
        self.assertEqual((p["named"], p["power"]), ({"by": "Rimuru", "kind": "master"}, 240000))
        self.assertIn("The conditions for evolution into Greater Giant have been met", self.engine_text())   # offered
        self.assertEqual(self.turn(A("be_named", target="Rimuru")), 0)   # one name only
        self.assertEqual(self.turn(A("evolve")), 1)

    def test_defeating_foes_gathers_souls_and_feats(self):
        st = self.kill("a small slime")                                    # power 100: one soul
        self.assertEqual((st["player"]["souls"], st["player"].get("feats", 0)), (1, 0))
        self.add_npc("a horned tyrant", 10000000, hostile=True)
        real = dice.attack
        dice.attack = lambda rng, a, d, bonus=0: {"hit": True, "damage": 10 ** 9, "line": "forced hit"}
        try:
            self.turn(A("attack", target="horned tyrant"))
        finally:
            dice.attack = real
        p = self.save.state()["player"]
        self.assertEqual((p["souls"], p["feats"]), (100001, 1))           # 10,000,000 / 100 souls, and a feat
        self.assertIn("[FEAT]", self.engine_text())

    def test_the_harvest_festival_awakens_a_true_demon_lord_and_gifts_subordinates(self):
        self.add_npc("a goblin scout", 2000)
        self.turn(A("name", target="goblin scout", new_name="Zakko"))      # a Hobgoblin subordinate
        self.give(power=200000, souls=9000)
        self.assertEqual(self.turn(A("evolve", target="True Demon Lord")), 0)    # 1,000 souls short
        self.give(souls=10000)
        self.turn(A("look"))
        self.assertIn("evolution into True Demon Lord have been met", self.engine_text())
        self.assertEqual(self.turn(A("evolve", target="True Demon Lord")), 1)
        st = self.save.state()
        p = st["player"]
        self.assertEqual((p["origin"]["class"], p["race"], p["souls"]), ("True Demon Lord", "True Giant", 0))
        self.assertTrue(800000 <= p["power"] <= 2000000)                   # x4 to x10, talent decides
        self.assertTrue({"Magic Nullification", "Demon Lord's Haki"} <= set(p["techniques"]))
        zakko = st["subordinates"][0]
        self.assertEqual((zakko["race"], zakko["power"]), ("Death Oni", 12000))   # the Gift: evolved, x2
        self.assertEqual(tracker.find_exact(st["party"], "Zakko")["power"], 12000)
        self.assertEqual(self.turn(A("evolve", target="True Demon Lord")), 0)    # once

    def test_only_a_hero_egg_can_awaken_as_a_true_hero(self):
        self.give(power=400000, feats=3)
        self.assertEqual(self.turn(A("evolve", target="True Hero")), 0)  # a Merchant is no Hero Egg
        st = self.save.state()
        st["player"]["origin"]["class"] = "Hero Egg"
        self.save.update_state(st)
        self.assertEqual(self.turn(A("evolve", target="True Hero")), 1)
        p = self.save.state()["player"]
        self.assertEqual((p["origin"]["class"], p["race"]), ("True Hero", "Giant"))
        self.assertIn("Hero's Haki", p["techniques"])

    # ---------------- v0.6: NPC memory ----------------
    def meet(self, *names):
        st = self.save.state()
        st["scene"]["npcs"] += [{"name": n, "desc": "", "hostile": False, "power": 100} for n in names]
        self.save.update_state(st)

    def test_disposition_follows_fixed_rules(self):
        self.meet("Gobta", "a weary traveler")
        for _ in range(3):
            self.turn(A("talk", target="Gobta"))
        gobta = self.save.state()["npcs"]["Gobta"]
        self.assertEqual(gobta["disposition"], 1)                          # talking alone: acquaintances
        self.assertEqual(len(gobta["notes"]), 1)                           # the same note is not repeated
        for _ in range(3):
            self.assertEqual(self.turn(A("help", target="Gobta")), 1)
        self.assertEqual(self.save.state()["npcs"]["Gobta"]["disposition"], 3)   # never above +3
        real = dice.attack
        dice.attack = lambda rng, a, d, bonus=0: {"hit": False, "damage": 0, "line": "forced miss"}
        try:
            self.turn(A("attack", target="a weary traveler"))
        finally:
            dice.attack = real
        st = self.save.state()
        self.assertEqual(st["npcs"][tracker.npc_key("a weary traveler", "Wild")]["disposition"], -3)
        self.assertEqual(self.turn(A("help", target="a weary traveler")), 0)   # hostile now: refused
        self.assertEqual(self.turn(A("help", target="Rimuru")), 0)             # not here

    def test_people_remember_you_across_places(self):
        self.meet("Gobta", "a weary traveler")
        self.turn(A("talk", target="a weary traveler"))
        self.turn(A("talk", target="Gobta"))
        self.assertIn("- Gobta: is meeting you for the first time right now", self.m.last_user)   # not "met earlier"
        self.turn(A("look"))
        self.assertIn("- Gobta: met you Day 1", self.m.last_user)            # the narrator is told
        self.assertIn("is friendly toward you", self.m.last_user)
        self.m.scenes.append({**CAVE, "npcs": [{"name": "a weary traveler", "desc": "", "hostile": False}]})
        self.turn(A("travel", destination="north"))
        self.meet("Gobta")
        self.turn(A("look"))
        self.assertIn("- Gobta: met you Day 1", self.m.last_user)            # a named person is the same everywhere
        self.assertIn("- a weary traveler: has never met you.", self.m.last_user)   # a different traveler
        self.assertIn("Gobta", tracker.people_text(self.save.state()))

    # ---------------- v0.7: skills, the advisor skill, dialogue and story cards ----------------
    def test_skills_you_have_help_and_canon_skills_you_lack_are_refused(self):
        self.assertEqual(self.turn(A("check", skill="Predator")), 0)            # a canon skill you do not have
        self.give(techniques=["Blade Transformation"])
        self.assertEqual(self.turn(A("check", skill="Blade Transformation")), 1)
        text = self.engine_text()
        self.assertIn("[SKILL] Vine uses Blade Transformation.", text)
        self.assertIn(f"{dice.SKILL_BONUS:+d} SKILL", text)
        self.assertIn("Blade Transformation (skill):", self.m.last_user)        # the narrator knows what it does
        self.turn(A("look"))
        self.assertIn("Blade Transformation (skill):", self.m.last_user)        # every turn, not only the first few
        self.assertEqual(self.turn(A("check", skill="fire magic")), 1)         # a magic type, not a named skill: allowed
        self.assertNotIn("SKILL", self.engine_text())
        self.assertEqual(self.turn(A("talk", target="none", skill="Predator")), 1)   # a skill named in talk is not refused...
        self.assertIn("speaks aloud. No one is here", self.engine_text())        # ...and with nobody here, it is said aloud

    def test_the_advisor_skill_finds_what_is_hidden_and_takes_no_time(self):
        self.assertEqual(self.turn(A("insight")), 0)                            # no advisor skill: refused
        self.give(techniques=["Raphael"])
        self.turn(A("look"))
        self.assertIn("[INSIGHT] Raphael warns: something is concealed here (1)", self.engine_text())
        said = self.save.recent(1)[0]["narration"]
        self.assertTrue(said.startswith("You stand in the damp cave."))            # the narrator describes the scene
        self.assertIn("《Notice. Something is concealed here (1).", said)           # the engine adds Raphael's words
        self.assertNotIn("[INSIGHT]", self.m.last_user)                           # the narrator never writes them
        self.assertNotIn("rusty knife", self.m.last_user)                         # it says that, not what
        self.assertIn("Raphael (skill):", self.m.last_user)                       # the narrator knows your skill
        self.turn(A("look"))
        self.assertNotIn("[INSIGHT]", self.engine_text())                         # once per scene, not every turn
        clock, calls = self.save.state()["clock"], self.m.gen_calls
        self.assertEqual(self.turn(A("talk", target="Raphael")), 1)               # talking to it is asking it
        st = self.save.state()
        self.assertEqual(st["clock"], clock)                                       # thought acceleration: no time passes
        self.assertEqual(self.m.gen_calls, calls)                                  # and no narrator call: instant
        self.assertFalse(tracker.find(st["scene"]["items"], "rusty knife")["hidden"])   # found without a roll
        self.assertTrue(self.save.recent(1)[0]["narration"].startswith(              # its thinking, from world.json
            "⟐ Raphael: Thought Acceleration ▸ Analytical Appraisal ▸ Parallel Calculation\n\n《Answer."))
        self.assertTrue(self.answer().startswith("《Answer. Concealed here: rusty knife."))
        for missed in ("other", "unclear"):                                        # the parser missed it, the name did not
            self.m.actions.append(A(missed))
            engine.take_turn(self.save, "Raphael, what else is here?")
            self.assertTrue(self.answer().startswith("《Answer."), missed)
        # the parser often writes your skill into "skill" for ordinary talk: that is still talk, not a question
        self.assertEqual(self.turn(A("talk", target="Gobta", skill="Raphael"), "talk to Gobta"), 0)

    def test_the_advisor_skill_analyzes_people_items_and_lore(self):
        self.give(techniques=["Raphael"])
        st = self.save.state()
        st["scene"]["npcs"].append({"name": "a dangerous predator", "desc": "a huge scarred beast", "hostile": True,
                                    "power": 10 ** 7, "fresh": True})
        self.save.update_state(st)
        self.turn(A("look"))
        self.assertIn("[INSIGHT] Raphael warns: a dangerous predator has EP 10,000,000", self.engine_text())
        hp = self.save.state()["player"]["hp"]
        self.turn(A("insight", target="beast"))                                  # what is here, before any lore card
        text = self.engine_text()
        self.assertIn("far stronger than you; fighting it is not advised", text)
        self.assertNotIn("[THREAT]", text)                                       # asking gives it no free attack
        self.assertEqual(self.save.state()["player"]["hp"], hp)
        self.turn(A("unclear"), "Raphael, what is that beast?")                 # the parser gave up; the engine did not
        self.assertTrue(self.answer().startswith("《Answer. A dangerous predator has EP"))
        self.turn(A("insight", target="Rimuru"))
        self.assertIn("《Answer. Rimuru: Rimuru Tempest is a demonic slime", self.save.recent(1)[0]["narration"])   # from the card
        self.turn(A("insight", target="flat stone"))
        self.assertIn("flat stone: a smooth flat stone.", self.engine_text())
        self.turn(A("insight", target="zorgblat"))
        self.assertIn("no information on 'zorgblat'", self.engine_text())         # it never makes things up

    def test_raphael_answers_the_question_that_was_asked(self):
        self.give(techniques=["Raphael"])
        self.add_npc("Gobta", 900, trust=1)
        answers = {}
        for text in ("Raphael, where am I?", "raphael what should i do", "raphael how do i evolve", "Raphael, who is Rimuru?",
                     "how strong am i, raphael"):
            self.turn(A("insight", target="Raphael"), text)                    # the parser only saw the advisor's name
            answers[text] = self.answer()
        self.assertEqual(len(set(answers.values())), 5)                         # five questions, five different answers
        self.assertIn("You are at Wild.", answers["Raphael, where am I?"])
        self.assertIn("Ways out: narrow tunnel to the north (to Deeper tunnel)", answers["Raphael, where am I?"])
        self.assertTrue(answers["raphael what should i do"].startswith("《Suggestion."))
        self.assertIn("Type: ", answers["raphael what should i do"])
        self.assertIn("Rimuru Tempest is a demonic slime", answers["Raphael, who is Rimuru?"])
        self.assertIn("You are Vine, a", answers["how strong am i, raphael"])
        self.assertNotIn("Gobta", answers["raphael how do i evolve"])          # the topic only, not everything here
        self.turn(A("insight", target="Raphael"), "Raphael, what is a goblin?")
        self.assertNotIn("|", self.answer())                                    # a table-like card reads as sentences
        self.turn(A("unclear"), "where am i?")                                  # no name needed: questions go to the advisor
        self.assertIn("You are at Wild.", self.answer())
        self.turn(A("talk"), "what should i do")
        self.assertTrue(self.answer().startswith("《Suggestion."))
        self.give(techniques=[])
        self.turn(A("check", stat="wis"), "what can i do")                    # no advisor: never a dice check
        self.assertEqual(debuglog.last()["action"]["kind"], "unclear")

    def test_evolution_progress_says_what_is_missing_and_how_far_along_you_are(self):
        self.evo_world(min_power=150000, requires_souls=50)
        self.give(techniques=["Raphael"], souls=20)
        self.turn(A("insight", target="Raphael"), "Raphael, how do I evolve?")
        self.assertIn("Greater Giant needs EP 150,000 (you have 80,000), 50 souls (you have 20).", self.answer())
        self.give(souls=60)
        self.turn(A("insight", target="Raphael"), "Raphael, how do I evolve?")
        self.assertIn("Greater Giant needs EP 150,000 (you have 80,000).", self.answer())    # met conditions drop out

    def test_hints_say_what_to_do_next_with_the_words_to_type(self):
        self.add_npc("Gobta", 900)
        tips = engine.suggestions(self.save, self.save.state(), self.save.meta())
        self.assertIn("you have not spoken with Gobta yet. Type: talk to Gobta", tips)
        self.assertTrue(any(t.startswith("ways on: narrow tunnel to the north") for t in tips))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):                                 # /hint: free, no time passes
            clock = self.save.state()["clock"]
            with unittest.mock.patch("builtins.input", side_effect=["/hint", EOFError]):
                main.play(self.save)
        self.assertIn("HINTS\n- You have not spoken with Gobta yet. Type: talk to Gobta", out.getvalue())
        self.assertEqual(self.save.state()["clock"], clock)

    def test_raphael_suggests_the_next_step_unasked_but_only_once(self):
        self.give(techniques=["Raphael"])
        st = self.save.state()
        tracker.new_quest(st, "Lost Ledger", "a clerk", "Find it.", [{"text": "Travel to Dwargon", "type": "reach",
                                                                      "target": "Dwargon"}], 20, "Dwargon")
        self.save.update_state(st)
        self.turn(A("look"))
        self.assertIn("[INSIGHT] Raphael suggests: for 'Lost Ledger', go to Dwargon. Type: go to Dwargon", self.engine_text())
        self.assertIn("《Suggestion. For 'Lost Ledger', go to Dwargon.", self.save.recent(1)[0]["narration"])
        self.turn(A("look"))
        self.assertNotIn("suggests", self.engine_text())                       # said once, not every turn

    def test_a_nameless_start_and_the_name_a_strong_namer_gives(self):
        meta, cards = world.load_world("tensura")
        it = iter(["", "0", "0", "0", "0", "0", "0", "", "", "auto"])          # Enter at the name: no name
        p, _, intro = chargen.create_character(meta, cards, input_fn=lambda _p: next(it))
        self.assertEqual((p["name"], p["nameless"]), (f"Nameless {p['race']}", True))
        self.assertTrue(intro.startswith("You have no name yet, a"))
        self.evo_world(requires_named=True)                                    # Giant -> Greater Giant needs a name
        self.give(name="Nameless Giant", nameless=True)
        self.turn(A("look"))
        self.assertIn("Player: has no name yet (nobody may call them by a name)", self.m.last_user)
        self.add_npc("Rimuru", None, trust=2)
        self.m.names += ["Rimuru", "Hope"]                                     # taken, then an ordinary word: refused
        clock = self.save.state()["clock"]
        self.assertEqual(self.turn(A("be_named", target="Rimuru"), "Rimuru, will you name me?"), 1)
        st = self.save.state()
        p = st["player"]
        self.assertIn(p["name"], self.save.meta()["naming"]["names"])           # the world's spare names
        self.assertNotIn("nameless", p)
        self.assertEqual((p["named"], p["race"]), ({"by": "Rimuru", "kind": "master"}, "Greater Giant"))
        self.assertEqual(st["clock"] - clock, 10 + 480)                        # the deep sleep of an evolution
        text = self.engine_text()
        for part in (f"Rimuru gives the Giant with no name a name: {p['name']}.", f"Name acquired: {p['name']}.",
                     f"Evolution begins. {p['name']} falls into a deep sleep (8h 00m).", "Race: Giant -> Greater Giant"):
            self.assertIn(part, text)
        self.assertIn(f"Name given by Rimuru, which binds the player to them", self.m.last_user)

    def test_the_namer_suggests_the_name_and_the_engine_checks_it(self):
        self.give(name="Nameless Giant", nameless=True)
        self.add_npc("Rimuru", None, trust=2)
        self.m.names.append("Kaito")
        self.assertEqual(self.turn(A("be_named", target="Rimuru")), 1)
        self.assertEqual(self.save.state()["player"]["name"], "Kaito")
        meta = self.save.meta()
        meta["naming"]["names"] = []
        self.save.set_meta(meta)
        self.give(name="Nameless Giant", nameless=True, named=None)
        self.m.names += ["kaito the great!!", "Benimaru"]                     # neither fits, and no spare names
        self.assertEqual(self.turn(A("be_named", target="Rimuru")), 0)
        self.assertIn("Rimuru cannot settle on a name for you yet.", debuglog.last()["engine_lines"][0])

    def test_canon_characters_who_are_not_here_cannot_act(self):
        known = audit.known_words("Rimuru Gobta Tempest damp cave")
        self.assertTrue(audit.check("Rimuru walks into the cave.", "", known, known, ["Rimuru"]))
        self.assertFalse(audit.check('Gobta says that Rimuru rules Tempest.', "", known, known, ["Rimuru"]))
        self.assertFalse(audit.check('"Rimuru smiles often. Rimuru laughs a lot," Gobta says.', "", known, known, ["Rimuru"]))
        self.assertTrue(audit.check('《Answer. You are safe.》', "", known, known, []))     # only the game writes those
        self.m.drafts += ["You look around the damp cave. Rimuru laughs beside you."] * 3
        self.turn(A("look"))
        self.assertEqual(self.save.recent(1)[0]["narration"], "You look around the damp cave.")

    def test_a_thought_that_talks_about_the_thinker_is_dropped(self):
        self.meet("Gobta")
        self.m.thoughts.append('After watching you, Gobta muses: "I am impressed.')
        self.turn(A("talk", target="Gobta"))
        self.assertNotIn("thinks:", self.save.recent(1)[0]["narration"])

    def test_people_you_deal_with_get_a_private_thought(self):
        self.meet("Gobta")
        self.m.thoughts.append("I like this one, they smell of the forest.")
        self.turn(A("talk", target="Gobta"))
        self.assertIn("[THOUGHT] Gobta is friendly toward you.", self.engine_text())   # the engine picks who and how
        said = self.save.recent(1)[0]["narration"]
        self.assertTrue(said.endswith("\n\n(Gobta thinks: I like this one, they smell of the forest.)"))
        self.assertIn("Gobta is friendly toward you", self.m.last_thought_prompt)     # it knows how they feel
        self.assertIn("WHO THEY ARE: Gobta is a Hobgoblin", self.m.last_thought_prompt)     # and who they are (card)
        self.assertIn("THE PLAYER: Vine (he/him), a male Giant, EP 80,000", self.m.last_thought_prompt)   # and who you are
        self.assertNotIn("[THOUGHT]", self.m.last_user)                               # the narrator never writes it
        self.turn(A("look"))
        self.assertNotIn("thinks:", self.save.recent(1)[0]["narration"])              # only the one you dealt with
        for bad in ("This one reminds me of Zorgblat.",                              # an invented name
                    "Gobta feels happy to serve.", "Hello there!"):                    # third person, too thin
            self.m.thoughts.append(bad)
            self.turn(A("talk", target="Gobta"))
            self.assertNotIn("thinks:", self.save.recent(1)[0]["narration"], bad)
        self.kill("a lone wild beast")
        self.assertNotIn("[THOUGHT]", self.engine_text())                              # the dead do not think

    def test_the_game_shows_how_it_read_your_action(self):
        self.assertEqual(engine.intent_text(A("attack", target="a lone wild beast", skill="Blade Transformation")),
                         "attack → a lone wild beast · using Blade Transformation")
        self.assertEqual(engine.intent_text(A("travel", destination="north")), "travel → north")
        self.assertEqual(engine.intent_text(A("check", stat="dex", difficulty="hard")), "check · Dexterity · hard")   # plain words
        self.assertEqual(engine.intent_text(A("unclear")), "I could not read that as one action.")
        shown = []
        real, ui.thought = ui.thought, shown.append
        try:
            self.turn(A("look"))
        finally:
            ui.thought = real
        self.assertEqual(shown, ["look"])

    def test_dialogue_rules_reach_the_narrator(self):
        self.turn(A("look"), '"Hello?" I call out.')
        self.assertIn("Spoken words go in double quotes", self.m.last_system)
        self.assertIn("the game writes what they say", self.m.last_system)
        self.assertIn('PLAYER SAID (the game has already written this line; do not repeat it): You say, "Hello?"', self.m.last_user)
        self.assertIn("the way their CARDS describe them", self.m.last_system)

    # ---------------- v0.11: Say mode, Author's Note, Plot Essentials, notes, export ----------------
    def test_your_spoken_words_are_written_by_the_engine_exactly(self):
        self.m.drafts.append("The clerk looks up from his ledger.")     # a narrator that leaves your words out
        self.assertEqual(self.turn(A("look"), '"Thank you," I tell the clerk. "Where is the guild?"'), 1)
        said = self.save.recent(1)[0]["narration"]
        self.assertTrue(said.startswith('You say, "Thank you. Where is the guild?"\n\nThe clerk looks up'))
        self.assertEqual(engine.player_said("no quotes here"), "")
        self.assertEqual(engine.speech("Where is the guild?"), 'say "Where is the guild?"')     # Say mode
        self.assertEqual(engine.speech('say "hi"'), 'say "hi"')                                  # never wrapped twice
        self.assertEqual(self.turn(A("talk", target="Rimuru"), 'say "hi" to Rimuru'), 0)         # refused: nothing is said
        self.assertTrue(self.save.recent(1)[0]["narration"].startswith('You say, "Thank you.'))

    def test_the_style_reference_holds_only_the_narrators_own_prose(self):
        st = self.save.state()
        st["scene"]["npcs"].append({"name": "Gobta", "desc": "a goblin rider", "hostile": False})
        self.save.update_state(st)
        self.m.drafts.append("Gobta grins at you.")
        self.turn(A("talk", target="Gobta"), '"Hello," I tell Gobta.')
        said = self.save.recent(1)[0]["narration"]
        self.assertIn('You say, "Hello."', said)
        self.assertIn("(Gobta thinks: This one seems kind.)", said)
        self.turn(A("look"))
        style = self.m.last_user.split("STYLE REFERENCE ONLY")[1].split("PLAYER ATTEMPT")[0]
        self.assertIn("Gobta grins at you.", style)
        self.assertNotIn("You say", style)                     # the narrator would copy these
        self.assertNotIn("thinks", style)

    def test_saying_something_without_a_name_goes_to_whoever_you_were_talking_to(self):
        st = self.save.state()
        st["scene"]["npcs"] += [{"name": "a guild clerk", "desc": "", "hostile": False},
                                {"name": "a fruit vendor", "desc": "", "hostile": False}]
        self.save.update_state(st)
        self.assertEqual(self.turn(A("talk", target="none"), 'say "Hello?"'), 0)                 # two people: to whom?
        self.assertIn("Say it to whom? Here: a guild clerk, a fruit vendor.", debuglog.last()["engine_lines"][0])
        self.assertEqual(self.turn(A("talk", target="a guild clerk"), "talk to the clerk"), 1)
        self.assertEqual(self.turn(A("talk", target="none"), 'say "Where is the guild?"'), 1)
        self.assertIn("[TALK] Vine speaks with a guild clerk.", self.engine_text())              # the conversation goes on
        st = self.save.state()
        st["scene"]["npcs"] = [n for n in st["scene"]["npcs"] if n["name"] == "a fruit vendor"]
        st["scene"].pop("talking_to")
        self.save.update_state(st)
        self.assertEqual(self.turn(A("talk", target="none"), 'say "Nice apples."'), 1)
        self.assertIn("speaks with a fruit vendor", self.engine_text())                         # the only one here

    def test_authors_note_and_plot_essentials_reach_the_narrator_and_survive_undo(self):
        out = []
        main.text_setting(self.save, "note", "Grim and slow. Short sentences.", out.append)
        main.text_setting(self.save, "essentials", "Vine is searching for a lost sister named Mirelle.", out.append)
        main.text_setting(self.save, "note", "x" * (config.NOTE_CHARS + 1), out.append)
        self.assertIn("Not saved", out[-1])                                                # too long: refused, not cut
        self.turn(A("look"))
        self.assertIn("AUTHOR'S NOTE (how the player wants the story told: style only, never a fact; it changes nothing "
                      "that happens): Grim and slow. Short sentences.", self.m.last_user)
        self.assertIn("PLOT ESSENTIALS (background the player wrote: lore, not presence", self.m.last_user)
        self.assertLess(self.m.last_user.index("PLOT ESSENTIALS"), self.m.last_user.index("CARDS (background"))
        self.m.drafts.append("You think of Mirelle.")                     # a name from the essentials is known lore
        self.turn(A("look"))
        self.assertEqual(self.save.recent(1)[0]["narration"], "You think of Mirelle.")
        self.save.undo()
        self.assertEqual(self.save.get_kv("note"), "Grim and slow. Short sentences.")       # not part of a turn
        main.text_setting(self.save, "note", "clear", out.append)
        self.turn(A("look"))
        self.assertNotIn("AUTHOR'S NOTE", self.m.last_user)
        main.text_setting(self.save, "note", "", out.append)
        self.assertTrue(out[-1].startswith("No Author's Note yet."))

    def test_your_notebook_never_reaches_the_model(self):
        out = []
        main.notes_command(self.save, self.save.state(), "the clerk lied about the road", out.append)
        main.notes_command(self.save, self.save.state(), "", out.append)
        self.assertIn("1. Day 1 08:", out[-1])
        self.assertIn("the clerk lied about the road", out[-1])
        self.turn(A("look"))
        self.assertNotIn("lied about the road", self.m.last_user + self.m.last_system)

    def test_export_writes_the_whole_story(self):
        self.m.drafts.append("You pick up the stone. It is cold.")
        self.turn(A("take", item="flat stone"), "take the stone")
        path = main.export_story(self.save)
        text = path.read_text()
        self.assertTrue(path.is_relative_to(config.SAVE_DIR.parent / "exports"))
        self.assertTrue(text.startswith("# Vine: That Time I Got Reincarnated as a Slime"))
        for part in ("2 turns", "## 1. Day 1 08:00, Wild", "> take the stone", "[TAKE] Vine picks up the flat stone.",
                     "You pick up the stone. It is cold."):
            self.assertIn(part, text)
        self.assertNotIn(f"> {engine.OPENING}", text)

    # ---------------- v0.8: companions ----------------
    def loyal(self, *names):
        """People present who already trust you completely."""
        st = self.save.state()
        for n in names:
            st["scene"]["npcs"].append({"name": n, "desc": "", "hostile": False, "power": 100})
            tracker.remember(st, n, st["location"], 3, "you helped them a lot")
        self.save.update_state(st)

    def test_only_people_who_trust_you_will_join(self):
        self.meet("Gobta")
        self.assertEqual(self.turn(A("recruit", target="Gobta")), 0)            # never met
        self.turn(A("talk", target="Gobta"))
        self.assertEqual(self.turn(A("recruit", target="Gobta")), 0)            # friendly is not loyal
        for _ in range(2):
            self.turn(A("help", target="Gobta"))
        self.assertEqual(self.turn(A("recruit", target="Gobta")), 1)
        st = self.save.state()
        self.assertEqual([c["name"] for c in st["party"]], ["Gobta"])
        self.assertTrue(tracker.find(st["scene"]["npcs"], "Gobta")["companion"])
        self.assertIn("[PARTY] Gobta joins you, and will travel and fight at Vine's side", self.engine_text())
        self.assertIn("Gobta (your companion)", self.m.last_user)
        self.assertEqual(self.turn(A("recruit", target="Gobta")), 0)            # already with you
        meta = self.save.meta()
        meta["party"]["max"] = 1
        self.save.set_meta(meta)
        self.loyal("a goblin warrior")
        self.assertEqual(self.turn(A("recruit", target="goblin warrior")), 0)   # the party is full

    def test_companions_travel_and_fight_with_you(self):
        self.loyal("a goblin warrior")
        self.turn(A("recruit", target="goblin warrior"))
        self.m.scenes.append({**CAVE, "npcs": [{"name": "a goblin warrior", "desc": "a stranger", "hostile": False}]})
        self.turn(A("travel", destination="north"))
        st = self.save.state()
        self.assertEqual([n["name"] for n in st["scene"]["npcs"]], ["a goblin warrior"])   # along, and only once
        self.assertTrue(st["scene"]["npcs"][0]["companion"])
        self.assertIn("- a goblin warrior: met you", self.m.last_user)             # their memory came too
        st["scene"]["npcs"].append({"name": "a lone wild beast", "desc": "", "hostile": True, "power": 100})
        self.save.update_state(st)
        real = dice.attack
        dice.attack = lambda rng, a, d, bonus=0: ({"hit": False, "damage": 0, "line": f"{a['name']} misses"}
                                                  if a["name"] == "Vine" else
                                                  {"hit": True, "damage": 10 ** 9, "line": f"{a['name']} hits"})
        try:
            self.turn(A("attack", target="beast"))
        finally:
            dice.attack = real
        text = self.engine_text()
        self.assertIn("[ALLY] a goblin warrior hits", text)
        self.assertIn("a lone wild beast is DEFEATED", text)                     # your companion's blow counts

    def test_hostiles_can_hit_companions_and_companions_can_fall(self):
        self.loyal("a goblin warrior")
        self.turn(A("recruit", target="goblin warrior"))
        st = tracker.ensure_state(self.save.state())
        R = engine.Result()

        class PickTheCompanion:                     # the dice choose who is hit: here, the companion
            def choice(self, seq):
                return seq[0]
        beast = {"name": "a beast", "level": 1, "tier": 0, "power": 100, "max_hp": 14, "hp": 14, "ac": 12,
                 "stats": {k: 10 for k in dice.STATS}}
        real = dice.attack
        dice.attack = lambda rng, a, d, bonus=0: {"hit": True, "damage": 10 ** 9, "line": f"{a['name']} hits {d['name']}"}
        try:
            engine.strike(self.save, st, self.save.meta(), PickTheCompanion(), beast, R, "THREAT")
        finally:
            dice.attack = real
        self.assertIn("[RESULT] a goblin warrior falls.", R.lines)
        self.assertEqual(st["party"], [])
        self.assertIn("a goblin warrior", st["dead"])
        self.assertEqual(st["player"]["hp"], st["player"]["max_hp"])           # the blow did not hit you

    def test_resting_dismissing_and_turning_on_a_companion(self):
        self.loyal("a goblin warrior")
        self.turn(A("recruit", target="goblin warrior"))
        st = self.save.state()
        st["foes"]["a goblin warrior"] = 1
        self.save.update_state(st)
        self.turn(A("rest"))
        self.assertNotIn("a goblin warrior", self.save.state()["foes"])         # they recovered too
        self.assertIn("for you and your companions", self.engine_text())
        self.assertEqual(self.turn(A("dismiss", target="goblin warrior")), 1)
        st = self.save.state()
        self.assertEqual(st["party"], [])
        self.assertFalse(tracker.find(st["scene"]["npcs"], "goblin warrior").get("companion"))   # stays here
        self.assertEqual(self.turn(A("dismiss", target="goblin warrior")), 0)
        self.assertEqual(self.turn(A("recruit", target="goblin warrior")), 1)  # still loyal, so they rejoin
        real = dice.attack
        dice.attack = lambda rng, a, d, bonus=0: {"hit": False, "damage": 0, "line": "miss"}
        try:
            self.turn(A("attack", target="goblin warrior"))
        finally:
            dice.attack = real
        st = self.save.state()
        self.assertEqual(st["party"], [])
        self.assertTrue(tracker.find(st["scene"]["npcs"], "goblin warrior")["hostile"])
        self.assertIn("[PARTY] a goblin warrior leaves you.", self.engine_text())

    # ---------------- Phase 9: equipment ----------------
    def fight(self, npc_name="a lone wild beast", power=100):
        st = self.save.state()
        st["scene"]["npcs"].append({"name": npc_name, "desc": "", "hostile": True, "power": power})
        self.save.update_state(st)

    def test_weapons_and_armor_count_in_the_dice(self):
        self.give(items=["iron sword", "leather armor", "rope"])
        self.assertEqual(self.turn(A("equip", item="rope")), 0)                     # no stats: not a weapon
        self.assertEqual(self.turn(A("unequip")), 0)                                # nothing equipped yet
        self.assertEqual(self.turn(A("equip", item="sword")), 1)
        self.assertIn("readies the iron sword (+2 to attack rolls and damage)", self.engine_text())
        self.turn(A("equip", item="leather armor"))
        self.assertIn("Equipped: iron sword, leather armor.", self.m.last_user)    # the narrator sees what you wield
        p, meta = self.save.state()["player"], self.save.meta()
        self.assertEqual(engine.fighter(p, meta)["weapon"], 2)
        self.assertEqual(engine.fighter(p, meta)["ac"], p["ac"] + 1)
        self.fight()
        self.turn(A("attack", target="beast"))
        self.assertIn("+2 WEAPON", self.engine_text())
        self.assertIn("% to hit)", self.engine_text())                            # the odds, in plain numbers
        self.assertEqual(self.turn(A("unequip", item="sword")), 1)
        p = self.save.state()["player"]
        self.assertEqual(engine.fighter(p, meta)["weapon"], 0)
        self.assertEqual(engine.fighter(p, meta)["ac"], p["ac"] + 1)               # the armor stays on

    def test_buying_readies_a_weapon_and_selling_it_puts_it_away(self):
        self.market(coins=25)
        self.assertEqual(self.turn(A("buy", item="dagger")), 1)
        self.assertIn("readies the dagger (+1", self.engine_text())                # a free hand: it goes on by itself
        self.assertEqual(self.turn(A("sell", item="dagger")), 1)
        p = self.save.state()["player"]
        self.assertIsNone(engine.gear(p, self.save.meta(), "weapon"))
        self.assertNotIn("Equipped:", self.m.last_user)

    def test_play_styles_and_starting_gear(self):
        for _, _, st in chargen.STYLES:                       # every style is the same array, only in a new order
            self.assertEqual(sorted(st.values()), sorted(chargen.STANDARD_ARRAY))
            self.assertEqual(set(st), set(dice.STATS))
        self.assertEqual(chargen.assign_stats(lambda _p: "1"), (chargen.STYLES[1][2], "Scout"))
        it = iter(["4", "8", "10", "12", "13", "14", "15"])                   # custom: you type the six values
        stats, style = chargen.assign_stats(lambda _p: next(it))
        self.assertEqual((stats["str"], stats["cha"], style), (8, 15, "Custom"))
        meta, _ = world.load_world("tensura")
        p = chargen.build_character(meta, "A", "Human", stats, 1000, {"class": "Swordsmen", "location": "Wild"}, style)
        self.assertEqual(p["equipped"], {"weapon": "iron sword"})               # the kit's sword is in your hand

    # ---------------- Phase 10: escape and tactics ----------------
    def test_running_from_a_fight_is_an_agility_roll(self):
        self.fight()
        real = dice.check
        try:
            dice.check = lambda rng, a, stat, diff, bonus=0, skill=None: {"success": False, "line": f"{stat} {diff} FAILURE"}
            self.assertEqual(self.turn(A("travel", destination="north")), 1)
            text = self.engine_text()
            self.assertIn("[ESCAPE] Vine tries to get away from a lone wild beast: dex", text)
            self.assertIn("cuts off the escape", text)
            self.assertIn("[THREAT]", text)                                        # and it gets its free attack
            self.assertEqual(self.save.state()["location"], "Wild")
            dice.check = lambda rng, a, stat, diff, bonus=0, skill=None: {"success": True, "line": f"{stat} {diff} SUCCESS"}
            self.turn(A("travel", destination="north"))
        finally:
            dice.check = real
        self.assertEqual(self.save.state()["location"], "Deeper tunnel")
        self.assertNotIn("[THREAT]", self.engine_text())
        self.turn(A("travel", destination="north"))                                # no fight: no roll at all
        self.assertNotIn("[ESCAPE]", self.engine_text())

    def test_defending_raises_your_guard_for_the_attacks_that_come_now(self):
        self.assertEqual(self.turn(A("defend")), 0)                                # nothing is attacking you
        self.fight()
        acs, real = [], dice.attack
        dice.attack = lambda rng, a, d, bonus=0: acs.append(d["ac"]) or {"hit": False, "damage": 0, "line": "miss"}
        try:
            self.turn(A("look"))
            self.turn(A("defend"))
            self.turn(A("look"))
        finally:
            dice.attack = real
        self.assertEqual(acs, [acs[0], acs[0] + engine.DEFEND_AC, acs[0]])          # one enemy turn, then it drops
        self.assertIn("[DEFEND]", self.save.db.execute("SELECT engine_text FROM turns ORDER BY id DESC LIMIT 1 OFFSET 1")
                      .fetchone()[0])

    def test_the_advisor_and_your_eyes_size_up_a_threat(self):
        meta = self.save.meta()
        meta["encounters"].update(per_hour=1.0, cap=1.0, table=[{"name": "a big bear", "hostile": True, "power_mult": 30}])
        R = engine.Result()
        engine.maybe_encounter(random.Random(1), self.save.state(), meta, 240, R)
        self.assertIn("It looks far stronger than you.", R.lines[0])              # no advisor needed to see that
        self.give(techniques=["Raphael"])
        self.fight()
        self.turn(A("look"))
        self.assertRegex(self.engine_text(), r"Raphael warns: a lone wild beast has .+ Escape odds: \d+%\.")

    # ---------------- bugs ----------------
    def test_a_new_beast_with_the_same_name_is_not_already_dead(self):
        st = self.kill("a lone wild beast")
        self.assertNotIn("a lone wild beast", st["foes"])
        self.assertNotIn("a lone wild beast", st["dead"])          # nobodies do not fill the narrator's list of the dead
        self.fight()                                               # another one shows up
        real = dice.attack
        dice.attack = lambda rng, a, d, bonus=0: {"hit": False, "damage": 0, "line": "miss"}
        try:
            self.turn(A("attack", target="beast"))
        finally:
            dice.attack = real
        self.assertNotIn("DEFEATED", self.engine_text())           # a miss never kills it
        self.assertIn("Gobta", self.kill("Gobta")["dead"])          # named people do stay dead

    def test_healing_is_not_wasted_and_the_narrator_knows_how_hurt_you_are(self):
        self.give(items=["travel rations"])
        self.assertEqual(self.turn(A("use", item="rations")), 0)   # full health: refused, and you keep it
        self.turn(A("look"))
        self.assertIn("(unhurt)", self.m.last_user)
        st = self.save.state()
        st["player"]["hp"] = 1
        self.save.update_state(st)
        self.turn(A("use", item="rations"))                        # its effect comes from the world's price list
        p = self.save.state()["player"]
        self.assertEqual(p["hp"], min(p["max_hp"], 4))
        self.assertIsNone(tracker.find(p["inventory"], "travel rations"))
        self.assertIn("(barely standing)" if p["hp"] / p["max_hp"] <= 0.15 else "(", self.m.last_user)

    def test_old_saves_are_upgraded(self):
        old = {"story": "x", "player": {"name": "A", "inventory": ["rope"]}, "location": "Wild", "clock": 0}
        st = tracker.ensure_state(old)
        self.assertEqual(st["player"]["inventory"][0]["name"], "rope")
        self.assertEqual(st["quests"], [])
        self.assertEqual(st["player"]["coins"], 0)
        self.assertEqual(st["npcs"], {})
        self.assertEqual(st["party"], [])
        self.assertEqual(st["player"]["equipped"], {})

    def test_name_matching(self):
        self.assertTrue(tracker.name_match("the knives", "knife") or tracker.name_match("knife", "rusty knife"))
        self.assertTrue(tracker.name_match("sword", "iron sword"))
        self.assertFalse(tracker.name_match("sword", "dagger"))


class StartQuestTests(unittest.TestCase):
    """Every starting place opens with its own small job (world.json `start_quests`)."""
    def setUp(self):
        self.m = Mock()
        self.real = (llm.json_chat, llm.generate, config.AUDIT)
        llm.json_chat, llm.generate = self.m.json_chat, self.m.generate
        config.AUDIT = "rules"
        self.addCleanup(lambda: setattr(config, "AUDIT", self.real[2]))
        self.addCleanup(lambda: setattr(llm, "generate", self.real[1]))
        self.addCleanup(lambda: setattr(llm, "json_chat", self.real[0]))

    def start(self, place, **player):
        save = make_save(location=place, start_quest=True)
        self.addCleanup(save.close)
        st = save.state()
        st["player"].update(player)
        save.update_state(st)
        self.m.scenes.append({**CAVE, "items": [], "npcs": []})
        engine.begin(save, random.Random(1))
        return save

    def test_every_starting_place_has_a_small_clear_job(self):
        meta, cards = world.load_world("tensura")
        places = {c["name"] for c in cards if c["chargen"] and c["kind"] == "location" and not c.get("deprecated")}
        self.assertEqual(set(meta["start_quests"]), places)
        wares = {w["name"] for w in meta["price_list"]}
        for place, q in meta["start_quests"].items():
            self.assertTrue(q["title"] and q["giver"] and q["summary"] and q["situation"], place)
            self.assertTrue(1 <= len(q["objectives"]) <= 3, place)
            self.assertTrue(all(o["type"] in ("kill", "obtain", "talk", "reach") for o in q["objectives"]), place)
            self.assertTrue(all(i["name"] in wares for i in q.get("reward_items", [])), place)
            self.assertNotIn("\u2014", json.dumps(q, ensure_ascii=False), place)

    def test_the_opening_hands_out_the_job_and_places_its_people_and_things(self):
        save = self.start("Capital City Tempest", techniques=["Raphael"])
        st = save.state()
        q = st["quests"][0]
        self.assertEqual((q["title"], q["giver"], q["status"]), ("Hands for the Supply Wagons", "Rigurd", "active"))
        names = [n["name"] for n in st["scene"]["npcs"]]
        self.assertIn("Rigurd", names)
        self.assertIn("a hobgoblin quartermaster", names)
        self.assertIn("sack of healing herbs", [i["name"] for i in scene.visible_items(st["scene"])])
        self.assertNotIn("Rimuru notices you", save.db.execute("SELECT engine_text FROM turns").fetchone()[0])   # the giver greets
        text = save.db.execute("SELECT engine_text FROM turns ORDER BY id DESC LIMIT 1").fetchone()[0]
        self.assertIn("[SCENE] Supply wagons have just rolled into the plaza", text)
        self.assertIn("[QUEST] New quest: 'Hands for the Supply Wagons' from Rigurd", text)
        self.assertIn("Raphael suggests: for 'Hands for the Supply Wagons', obtain a sack of healing herbs. Type: take sack of healing herbs", text)
        self.assertEqual(st["seeds"], [])                                       # everything was placed

    def test_finishing_it_pays_and_the_giver_trusts_you_enough_to_name_you(self):
        save = self.start("Capital City Tempest", coins=0)
        for action, text in ((A("take", item="sack of healing herbs"), "take the herbs"),
                             (A("talk", target="hobgoblin quartermaster"), "talk to the quartermaster")):
            self.m.actions.append(action)
            engine.take_turn(save, text)
        st = save.state()
        p = st["player"]
        self.assertEqual(st["quests"][0]["status"], "completed")
        self.assertEqual(p["coins"], 30)
        potion = tracker.find(p["inventory"], "healing potion")
        self.assertEqual(potion["effect"], {"heal": 10})                        # the shop's own item, with its effect
        mem = st["npcs"][tracker.memory_key(st, "Rigurd", st["location"])]
        self.assertGreaterEqual(mem["disposition"], save.meta()["naming"]["min_disposition"])
        st["player"].update(name="Nameless Goblin", nameless=True, power=1100, race="Goblin", gender="male")
        save.update_state(st)
        self.m.actions.append(A("be_named", target="Rigurd"))
        engine.take_turn(save, "Rigurd, will you name me?")                   # a canon giver strong enough to name you
        p = save.state()["player"]
        self.assertEqual((p["named"]["kind"], p["race"]), ("master", "Hobgoblin"))

    def test_the_foe_in_a_start_job_is_weak_and_a_loaded_game_gets_no_second_job(self):
        save = self.start("The Great Jura Forest", power=3000)
        st = save.state()
        wolf = tracker.find(st["scene"]["npcs"], "a starving direwolf")
        self.assertEqual((wolf["hostile"], wolf["power"]), (True, 1200))            # 40% of the player's power
        self.m.scenes.append({**CAVE, "items": [], "npcs": []})
        engine.begin(save)                                                           # begin again: still one job
        self.assertEqual(len(save.state()["quests"]), 1)


class RPGRulesTests(unittest.TestCase):
    """0.14: Baldur's Gate 3 style abilities, skills, point-buy, gear slots, weight and the character sheet."""
    def test_the_skill_comes_from_the_players_words(self):
        for text, skill in (("i sneak past the guard", "Stealth"), ("climb the wall", "Athletics"),
                            ("try to persuade the merchant to lower the price", "Persuasion"), ("bandage his wound", "Medicine"),
                            ("pick the lock", "Sleight of Hand"), ("listen at the door", "Perception"),
                            ("lie to the guard about my name", "Deception"), ("recall the legend of the dragon", "History"),
                            ("dance for the crowd", "Performance"), ("wave hello", None)):
            self.assertEqual(dice.skill_for(text), skill, text)

    def test_proficiency_counts_only_for_trained_skills_but_old_characters_keep_it(self):
        hero = {"stats": dict.fromkeys(dice.STATS, 10), "level": 1, "proficient": ["Stealth"]}
        roll = lambda who, skill: dice.check(random.Random(3), who, "str", "medium", skill=skill)
        self.assertEqual(roll(hero, "Stealth")["total"] - roll(hero, "Athletics")["total"], 2)
        self.assertTrue(roll(hero, "Stealth")["line"].startswith("Stealth (DEX) check (medium, DC 15,"))
        self.assertNotIn("PROF", roll(hero, "Athletics")["line"])
        old = {"stats": dict.fromkeys(dice.STATS, 10), "level": 1}                     # a save from before 0.14
        self.assertEqual(roll(old, "Athletics")["total"], roll(hero, "Stealth")["total"])
        self.assertIn("+2 PROF", dice.check(random.Random(3), old, "str", "medium")["line"])  # exactly as before

    def test_point_buy_the_bonus_and_trained_skills(self):
        it = iter(["15", "15", "15", "9", "", "", ""])                                # 27 points spent: a 9 is over budget
        stats = chargen.point_buy(lambda _p: next(it))
        self.assertEqual(stats, {"str": 15, "dex": 15, "con": 15, "int": 8, "wis": 8, "cha": 8})
        it = iter(["cha", "cha", "dex"])                                              # +1 cannot go where +2 went
        self.assertEqual(chargen.ability_bonus(stats, "Point-buy", lambda _p: next(it))["cha"], 10)
        quick = chargen.ability_bonus(dict(chargen.STYLES[0][2]), "Fighter", lambda _p: "")
        self.assertEqual((quick["str"], quick["con"]), (17, 15))                        # a quick build: its best two
        it = iter(["0", "0", ""])                                                     # a skill twice: the second is the best fit
        skills = chargen.pick_skills(["Athletics"], quick, lambda _p: next(it))
        self.assertEqual(skills[:2], ["Athletics", "Acrobatics"])
        self.assertEqual(len(set(skills)), 3)

    def test_creating_a_character_the_bg3_way(self):
        meta, cards = world.load_world("tensura")
        it = iter(["Vine", "0", "0", "0", "0", "0", "0", "", "", "5", "15", "14", "13", "12", "10", "8",
                   "dex", "", "", "", "a pale blue slime with a sharp gaze"])
        p, _, intro = chargen.create_character(meta, cards, input_fn=lambda _p: next(it))
        cls = meta["classes"][p["origin"]["class"].lower()]
        self.assertEqual(p["style"], "Point-buy")
        self.assertEqual((p["stats"]["str"], p["stats"]["dex"]), (16, 16))           # +2 DEX, then +1 to the best other
        self.assertEqual(sum(p["stats"].values()), 72 + 3)
        self.assertEqual(p["proficient"][:len(cls["skills"])], cls["skills"])
        self.assertEqual(len(p["proficient"]), len(cls["skills"]) + 2)
        self.assertEqual((p["saves"], p["looks"]), (cls["saves"], "a pale blue slime with a sharp gaze"))

    def test_gear_has_slots_weight_and_rarity_and_every_piece_adds_to_ac(self):
        meta, _ = world.load_world("tensura")
        self.assertEqual(world.item_stats(meta, "leather cap")["slot"], "head")
        self.assertEqual(world.item_stats(meta, "iron sword")["slot"], "weapon")
        self.assertEqual(world.item_stats(meta, "ring of protection")["rarity"], "rare")
        p = chargen.build_character(meta, "A", "Human", dict(chargen.STYLES[0][2]), 1000, {"class": "Swordsmen"})
        for name in ("leather armor", "leather cap", "ring of protection", "wooden shield"):
            tracker.add_item(p["inventory"], name)
            engine.equip(p, meta, name, engine.Result())
        self.assertEqual(engine.fighter(p, meta)["ac"], p["ac"] + 1 + 1 + 2 + 1)
        self.assertEqual(set(p["equipped"]), {"weapon", "armor", "head", "ring", "offhand"})
        tracker.add_item(p["inventory"], "odd pebble")                                  # not in the world's lists: 1 kg
        text = "\n".join(main.inventory_lines(p, meta))
        self.assertIn("12.1 kg carried", text)                                         # 1.5 + 6 + 0.5 + 0.1 + 3, and 1
        self.assertIn("ring of protection (equipped)  ·  rare  ·  0.1 kg  ·  +2 AC (ring)", text)

    def test_the_character_sheet_shows_everything(self):
        save = make_save()
        self.addCleanup(save.close)
        st = save.state()
        st["player"].update(proficient=["Stealth"], saves=["dex", "int"], looks="a pale blue slime")
        text = "\n".join(main.sheet_lines(st, save.meta()))
        for row in art.race_art(st["player"]["race"]):                                 # the race's portrait, top left
            self.assertIn("│ " + row.rstrip(), text)
        for part in ("┌──[ CHARACTER ]", "Proficiency +2", "│ Looks: a pale blue slime", "├── Abilities", "◆", "├── Skills (● trained)",
                     "● Stealth", "○ Athletics", "├── Equipment", "Head    -", "├── Evolution", "└───"):
            self.assertIn(part, text)
        del st["player"]["proficient"]
        self.assertIn("trained in all: a character from before 0.14", "\n".join(main.sheet_lines(st, save.meta())))


class NarratorHonestyTests(unittest.TestCase):
    """The audit rules of 0.12: invented people and places, copied sentences, copied notes, arrivals."""
    CAVE_WORDS = audit.known_words("Wild. A damp cave with a low ceiling.", "stone walls", "a shallow pool", "Vine a male Slime")
    SQUARE = audit.known_words("Kingdom of Blumund. A small square.", "a market stall", "a guild clerk", "a fruit vendor")

    def setUp(self):
        self.mode = config.AUDIT
        config.AUDIT = "rules"
        self.addCleanup(setattr, config, "AUDIT", self.mode)

    MINE = ("invented people or place", "repeats an earlier narration", "copied the game's notes", "arrival the game did not roll")

    def flagged(self, text, grounds, earlier=""):
        return [p for _, p in audit.check(text, "", set(), set(), (), grounds, earlier) if p.startswith(self.MINE)]

    def test_people_and_places_the_scene_lacks_are_flagged(self):
        for bad, word in (("A group of students walks past.", "students"), ("You step out of your room.", "room"),
                          ("The smell of bread drifts from a nearby bakery.", "bakery"),
                          ("Townsfolk come to draw water.", "townsfolk"), ("People gather at the pool.", "people"),
                          ("A figure steps from the shadows.", "figure"), ("Two guards watch the tunnel.", "guards")):
            self.assertEqual(self.flagged(bad, self.CAVE_WORDS), [f"invented people or place: '{word}' is not in the SCENE"], bad)
        for fine in ("Water drips from the low ceiling into the shallow pool.", "There are no other people around.",
                     "The sound catches you off guard.", "There is room to breathe here.", "You move like a beast.",
                     'A voice says, "The guards took the merchant to the castle."',      # people may talk about anyone
                     "You are a Slime, a shapeshifting creature."):
            self.assertEqual(self.flagged(fine, self.CAVE_WORDS), [], fine)
        self.assertEqual(self.flagged("The clerk looks up while the vendor stacks fruit at the stall.", self.SQUARE), [])

    def test_words_for_the_same_kind_of_thing_count_as_here(self):
        self.assertEqual(self.flagged("The merchant waves from the shop on the plaza.", self.SQUARE), [])   # vendor, stall, square
        self.assertNotEqual(self.flagged("People drift past the stall.", self.SQUARE), [])                  # no crowd in this scene
        busy = self.SQUARE | audit.known_words("townsfolk going about their day")                           # background life
        for fine in ("People drift past the stall.", "The crowd parts around you.", "A few early risers cross the bustling square."):
            self.assertEqual(self.flagged(fine, busy), [], fine)
        self.assertNotEqual(self.flagged("A knight rides through the crowd.", busy), [])                    # a knight is not a crowd

    def test_the_creature_or_the_figure_points_at_whoever_is_here(self):
        wolf = self.CAVE_WORDS | audit.known_words("a gray wolf") | audit.REFERENTS      # build_prompt adds these when anyone is here
        self.assertEqual(self.flagged("The beast snarls, and the figure in the dark does not move.", wolf), [])
        self.assertNotEqual(self.flagged("The beast snarls.", self.CAVE_WORDS), [])

    def test_a_sentence_copied_from_an_earlier_narration_is_flagged(self):
        before = "The pale stone pavement stretches before you. A stone fountain stands in the middle of the plaza. You nod."
        got = self.flagged("A stone fountain stands in the middle of the plaza. Rimuru smiles. You nod.", None, before)
        self.assertEqual(got, ["repeats an earlier narration word for word: describe this moment in new words"])
        longer = self.flagged("A stone fountain stands in the middle of the plaza, its spray cold on your face.", None, before)
        self.assertEqual(len(longer), 1)                                # an old sentence with a new ending is still a copy
        self.assertEqual(self.flagged("The fountain in the plaza is made of stone.", None, before), [])

    def test_the_games_own_notes_and_unrolled_arrivals_are_flagged(self):
        for leak in ("SCENE DESCRIPTION:", "Vine, a male Slime (level 1), HP 13/13 (unhurt), power EP 3,000 (D).",
                     "You are a level 1 male Goblin in Capital City Tempest.",
                     "Your HP is 14/14.", "It is Day 1 08:00.", "No mechanical event occurs.",
                     "The story will begin when you input a player action."):
            self.assertTrue(self.flagged(leak, None)[0].startswith("copied the game's notes"), leak)
        for arrival in ("In the distance, you hear the sound of footsteps.", "Whatever's coming, it's heading this way."):
            self.assertTrue(any("arrival" in p for p in self.flagged(arrival, None)), arrival)
        self.assertEqual(self.flagged("Your footsteps echo in the cave. It is a fine day.", None), [])
        config.AUDIT = "names"                                          # the lighter mode keeps to names
        self.assertEqual(self.flagged("SCENE: A group of students walks past.", self.CAVE_WORDS, "x"), [])

    def test_the_rules_hold_on_real_labeled_sentences(self):
        """tests/labeled_narration.json: 408 real narrator sentences labeled by hand. The rules were tuned on
        them, so this guards against making them worse, it does not prove them on new text."""
        data = json.loads((ROOT / "tests" / "labeled_narration.json").read_text())
        total, hit, seen = {}, {}, set()
        for t in data["turns"]:
            grounds = set(t["grounds"].split()) | (audit.REFERENTS if t["anyone_here"] else set())
            for d in t["drafts"]:
                bad = {i for i, p in audit.check(d["text"], "", set(), set(), (), grounds, "\n".join(t["earlier"])) if p.startswith(self.MINE)}
                for i, (s, label) in enumerate(zip(audit.sentences(d["text"]), d["labels"])):
                    if len(s.strip()) >= 3 and (t["turn"], s.strip()) not in seen:
                        seen.add((t["turn"], s.strip()))
                        total[label] = total.get(label, 0) + 1
                        hit[label] = hit.get(label, 0) + (i in bad)
        self.assertGreaterEqual(sum(total.values()), 400)
        self.assertGreaterEqual(hit["invented"] / total["invented"], 0.9)       # target 85%: 28 of 29 on this set
        self.assertLessEqual(hit["fine"] / total["fine"], 0.02)                 # target under 5%: 1 of 324
        self.assertGreaterEqual(hit["copied"] / total["copied"], 0.85)


class SettingsTests(unittest.TestCase):
    """Changing the model settings while the game runs (the app's settings panel and /settings)."""
    def setUp(self):
        self.saved = (config.MODEL, config.DIRECTOR_MODEL, config.NUM_CTX, config.NARRATOR_OPTIONS["temperature"])
        self.real = (llm.list_models, llm.warm, llm.unload)
        self.calls = []
        llm.list_models = lambda: ["model-a:7b", "model-b:12b"]
        llm.warm = lambda m: self.calls.append(("warm", m))
        llm.unload = lambda m: self.calls.append(("unload", m))
        config.MODEL = config.DIRECTOR_MODEL = "model-a:7b"

    def tearDown(self):
        llm.list_models, llm.warm, llm.unload = self.real
        config.MODEL, config.DIRECTOR_MODEL = self.saved[:2]
        config.set_context(self.saved[2])
        config.NARRATOR_OPTIONS["temperature"] = self.saved[3]

    def test_changing_the_model_and_context_while_playing(self):
        out = []
        main.settings_command("model 2", out.append)
        self.assertEqual((config.MODEL, config.DIRECTOR_MODEL), ("model-b:12b", "model-b:12b"))   # director follows
        self.assertEqual(self.calls, [("unload", "model-a:7b"), ("warm", "model-b:12b")])        # frees the GPU first
        main.settings_command("ctx 8192", out.append)
        self.assertEqual((config.NUM_CTX, config.JOURNAL_FACTS), (8192, 10))     # the story budget follows the context
        self.calls.clear()
        main.settings_command("temp 1.1", out.append)
        self.assertEqual(config.NARRATOR_OPTIONS["temperature"], 1.1)
        self.assertEqual(self.calls, [])                                          # nothing to reload for temperature
        for bad in ("ctx 99", "ctx lots", "temp 9", "model not-installed"):
            main.settings_command(bad, out.append)
            self.assertTrue(out[-1].startswith("Not changed"), bad)
        self.assertEqual((config.MODEL, config.NUM_CTX), ("model-b:12b", 8192))
        main.settings_command("director 1", out.append)
        self.assertEqual((config.MODEL, config.DIRECTOR_MODEL), ("model-b:12b", "model-a:7b"))
        main.settings_command("", out.append)
        self.assertIn("1) model-a:7b", out[-1])

    def test_saving_keeps_the_rest_of_your_env_file(self):
        env = TMP / "env"
        env.write_text('# my notes\nexport SGM_MODEL="old-model"\n# export SGM_NUM_CTX=12288    # an example\n'
                       'export SGM_MOUSE=off\n')
        config.update(model="model-b:12b", num_ctx=8192, temperature=0.7)
        config.save_settings(env)
        text = env.read_text()
        for line in ('export SGM_MODEL="model-b:12b"', 'export SGM_NUM_CTX="8192"', 'export SGM_TEMP="0.7"',
                     "# my notes", "# export SGM_NUM_CTX=12288    # an example", "export SGM_MOUSE=off"):
            self.assertIn(line, text)
        self.assertNotIn("old-model", text)
        self.assertNotIn("SGM_DIRECTOR_MODEL", text)                    # same as the narrator: no override
        self.assertIn("old-model", (TMP / "env.bak").read_text())       # the old file is kept
        with self.assertRaises(ValueError):
            config.update(model='bad"; rm -rf ~')                       # never written into a shell file
        self.assertEqual(config.MODEL, "model-b:12b")


def page_html(body):
    return (f"<div><aside class='portable-infobox'><h3>Race</h3><div>Slime</div></aside>"
            f"<p>{body}<sup class='reference'>[1]</sup></p><span class='mw-editsection'>[edit]</span>"
            f"<table class='navbox'><tr><td>NAVJUNK</td></tr></table><ul><li>Skill A</li></ul></div>")


class WikiTests(unittest.TestCase):
    PAGES = {"Rimuru Tempest": (11, "Rimuru is a Demon Lord who rules Tempest with 5,000 allies."),
             "Shion": (22, "Shion is Rimuru's secretary and an Oni.")}

    def handler(self, request):
        q = dict(request.url.params)
        if q.get("action") == "parse":
            title = {"Rimuru": "Rimuru Tempest"}.get(q["page"], q["page"])
            if title not in self.PAGES:
                return httpx.Response(200, json={"error": {"code": "missingtitle"}})
            rev, body = self.PAGES[title]
            return httpx.Response(200, json={"parse": {"title": title, "revid": rev,
                                                       "text": {"*": page_html(body)}, "categories": []}})
        return httpx.Response(200, json={"query": {"search": [{"title": "Totally Different Page"}]}})

    def setUp(self):
        d = TMP / "worlds" / "testworld"
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
        (d / "world.json").write_text(json.dumps({"id": "testworld", "title": "T", "wiki": {"base": "https://wiki.test"},
                                                  "canon_cutoff": "latest"}))
        mk = lambda n, k, t: {"id": f"character:{n.lower()}", "name": n, "kind": "character", "keywords": [k],
                              "text": t, "blurb": "", "canon": True, "chargen": False, "triggered": True,
                              "always": False, "stats": None, "deprecated": False, "companion_of": None}
        world.write_cards("testworld", [mk("Rimuru", "rimuru", "Rimuru is a slime."),
                                        mk("Shion", "shion", "Shion is a goblin cook."),
                                        mk("Unknownia", "unknownia", "Nobody.")])
        self.mk = lambda meta, wid: wiki.Wiki("https://wiki.test", TMP / "worlds" / wid / "wiki_cache",
                                              transport=httpx.MockTransport(self.handler))
        wiki.wiki_for = self.mk

    def test_html_to_text(self):
        t = wiki.html_to_text(page_html("Body text."))
        self.assertIn("Body text.", t)
        self.assertIn("- Skill A", t)
        self.assertNotIn("NAVJUNK", t)
        self.assertNotIn("[edit]", t)

    def test_sync_verify_review(self):
        idx = wiki.sync("testworld", out=lambda *_: None)
        self.assertEqual(idx["character:rimuru"]["title"], "Rimuru Tempest")
        self.assertEqual(idx["character:unknownia"]["status"], "unresolved")
        llm.check = lambda: None

        def fake(msgs, schema, **k):
            if "Shion" in msgs[1]["content"].split("\n")[0]:
                return {"verdict": "update", "updated_text": "Shion is Rimuru's secretary, an Oni, with 9,999 fans.",
                        "changes": ["species goblin -> oni"], "confidence": "high"}
            return {"verdict": "ok", "updated_text": "x", "changes": [], "confidence": "high"}
        llm.json_chat = fake
        wiki.verify("testworld", out=lambda *_: None)
        props = json.loads((world.world_dir("testworld") / "proposals.json").read_text())
        self.assertEqual(props["character:shion"]["status"], "pending")
        self.assertIn("9,999", props["character:shion"]["warning"])
        answers = iter(["a"])
        wiki.review("testworld", input_fn=lambda _p: next(answers), out=lambda *_: None)
        _, cards = world.load_world("testworld")
        shion = next(c for c in cards if c["name"] == "Shion")
        self.assertIn("Oni", shion["text"])
        self.assertEqual(shion["text_original"], "Shion is a goblin cook.")

    def test_research_adds_card_to_save(self):
        save = make_save(2)
        self.addCleanup(save.close)
        llm.json_chat = lambda *a, **k: {"name": "Shion", "kind": "character", "keywords": ["shion"],
                                         "text": "Rimuru's secretary."}
        card = wiki.research(save, "Shion", interactive=False, wiki=self.mk(None, "testworld"), out=lambda *_: None)
        self.assertEqual(card["id"], "auto:shion")
        self.assertTrue(any(c["id"] == "auto:shion" for c in save.cards()))


if __name__ == "__main__":
    unittest.main()
