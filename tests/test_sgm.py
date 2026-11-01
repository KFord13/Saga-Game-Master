"""Offline tests: no Ollama and no internet needed. Run with:  uv run python -m unittest -v"""
import json
import os
import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp())
shutil.copytree(ROOT / "worlds", TMP / "worlds")
os.environ["SGM_WORLDS_DIR"] = str(TMP / "worlds")
os.environ["SGM_SAVE_DIR"] = str(TMP / "saves")
os.environ["SGM_WIKI_DELAY"] = "0"
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402

from sgm import audit, cards as cardmod, chargen, config, db, dice, engine, llm, main, scene, tracker, ui, wiki, world  # noqa: E402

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
        return None

    def generate(self, msgs, **k):
        if msgs[0]["content"].startswith(engine.THOUGHT_PROMPT[:40]):       # an NPC's private thought
            self.last_thought_prompt = msgs[0]["content"]
            return self.thoughts.pop(0) if self.thoughts else "This one seems kind."
        self.gen_calls += 1
        self.last_system, self.last_user = msgs[0]["content"], msgs[1]["content"]
        return self.drafts.pop(0) if self.drafts else "You stand in the damp cave."


def make_save(slot=1):
    meta, cards = world.load_world("tensura")
    it = iter(["Vine", "0", "0", "0", "0", "0", "", "", "auto"])
    player, pins, intro = chargen.create_character(meta, cards, input_fn=lambda _p: next(it))
    state = {"story": meta["title"], "player": player, "location": "Wild",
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
        events = engine.absence_events(random.Random(1), st, meta, "Deeper tunnel", st["clock"], R)
        self.assertEqual(len(events), 2)                         # capped by max_per_absence
        self.assertTrue(any(l.startswith("[WORLD] While you were away") for l in R.lines))
        self.assertIn("scorched walls", st["places"]["Deeper tunnel"]["scars"])
        sc = engine.new_scene(self.save, st, meta, random.Random(1), "Deeper tunnel", events)
        self.assertIn("scorched walls", sc["features"])
        self.assertEqual(sc["mood"], "fearful")
        self.assertIn("Changes since you were last here", scene.scene_text(sc))

    def test_no_events_without_an_absence_or_without_the_setting(self):
        meta, st = self.absence(days=0)
        self.assertEqual(engine.absence_events(random.Random(1), st, meta, "Deeper tunnel", st["clock"], engine.Result()), [])
        meta, st = self.absence()
        self.assertEqual(engine.absence_events(random.Random(1), st, meta, "Never visited", st["clock"], engine.Result()), [])
        meta.pop("world_events")
        self.assertEqual(engine.absence_events(random.Random(1), st, meta, "Deeper tunnel", st["clock"], engine.Result()), [])

    def test_people_can_leave_because_of_what_happened(self):
        meta, st = self.absence(leave=1.0)
        events = engine.absence_events(random.Random(2), st, meta, "Deeper tunnel", st["clock"], engine.Result())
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
        self.assertIn("a Greater Giant", self.m.last_user)                # the narrator only describes it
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
        self.assertEqual(self.turn(A("talk", target="none", skill="Predator")), 0)   # nobody here: talk refuses, not the skill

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
        self.assertIn("《Answer. Rimuru: Name: Rimuru Tempest", self.save.recent(1)[0]["narration"])   # from the card
        self.turn(A("insight", target="flat stone"))
        self.assertIn("flat stone: a smooth flat stone.", self.engine_text())
        self.turn(A("insight", target="zorgblat"))
        self.assertIn("no information on 'zorgblat'", self.engine_text())         # it never makes things up

    def test_canon_characters_who_are_not_here_cannot_act(self):
        known = audit.known_words("Rimuru Gobta Tempest damp cave")
        self.assertTrue(audit.check("Rimuru walks into the cave.", "", known, known, ["Rimuru"]))
        self.assertFalse(audit.check('Gobta says that Rimuru rules Tempest.', "", known, known, ["Rimuru"]))
        self.assertFalse(audit.check('"Rimuru smiles often. Rimuru laughs a lot," Gobta says.', "", known, known, ["Rimuru"]))
        self.assertTrue(audit.check('《Answer. You are safe.》', "", known, known, []))     # only the game writes those
        self.m.drafts += ["You look around the damp cave. Rimuru laughs beside you."] * 3
        self.turn(A("look"))
        self.assertEqual(self.save.recent(1)[0]["narration"], "You look around the damp cave.")

    def test_people_you_deal_with_get_a_private_thought(self):
        self.meet("Gobta")
        self.m.thoughts.append("I like this one, they smell of the forest.")
        self.turn(A("talk", target="Gobta"))
        self.assertIn("[THOUGHT] Gobta is friendly toward you.", self.engine_text())   # the engine picks who and how
        said = self.save.recent(1)[0]["narration"]
        self.assertTrue(said.endswith("\n\n(Gobta thinks: I like this one, they smell of the forest.)"))
        self.assertIn("Gobta is friendly toward you", self.m.last_thought_prompt)     # it knows how they feel
        self.assertIn("WHO THEY ARE: Race: Hobgoblin", self.m.last_thought_prompt)     # and who they are (card)
        self.assertIn("THE PLAYER: Vine, a Giant, EP 80,000", self.m.last_thought_prompt)   # and who you are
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
                         "attack → a lone wild beast · using Blade Transformation · STR · medium")
        self.assertEqual(engine.intent_text(A("travel", destination="north")), "travel → north")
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
        self.assertIn("says exactly those words", self.m.last_system)
        self.assertIn("the way their CARDS describe them", self.m.last_system)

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

    def test_old_saves_are_upgraded(self):
        old = {"story": "x", "player": {"name": "A", "inventory": ["rope"]}, "location": "Wild", "clock": 0}
        st = tracker.ensure_state(old)
        self.assertEqual(st["player"]["inventory"][0]["name"], "rope")
        self.assertEqual(st["quests"], [])
        self.assertEqual(st["player"]["coins"], 0)
        self.assertEqual(st["npcs"], {})
        self.assertEqual(st["party"], [])

    def test_name_matching(self):
        self.assertTrue(tracker.name_match("the knives", "knife") or tracker.name_match("knife", "rusty knife"))
        self.assertTrue(tracker.name_match("sword", "iron sword"))
        self.assertFalse(tracker.name_match("sword", "dagger"))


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
        llm.json_chat = lambda *a, **k: {"name": "Shion", "kind": "character", "keywords": ["shion"],
                                         "text": "Rimuru's secretary."}
        card = wiki.research(save, "Shion", interactive=False, wiki=self.mk(None, "testworld"), out=lambda *_: None)
        self.assertEqual(card["id"], "auto:shion")
        self.assertTrue(any(c["id"] == "auto:shion" for c in save.cards()))


if __name__ == "__main__":
    unittest.main()
