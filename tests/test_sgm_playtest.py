"""Tests for the playtest harness. Offline: a scripted stand-in plays the model, so every scenario file
is played for real through the engine, and its checks are checked."""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp())
shutil.copytree(ROOT / "worlds", TMP / "worlds")
os.environ.setdefault("SGM_WORLDS_DIR", str(TMP / "worlds"))
os.environ.setdefault("SGM_SAVE_DIR", str(TMP / "saves"))
os.environ.setdefault("SGM_DEBUG", "0")
sys.path.insert(0, str(ROOT))

from sgm import audit, config, debuglog, engine, llm, playtest, scene  # noqa: E402

QUESTS = {goal: {"title": "A Small Job", "giver": "a guild clerk", "summary": "Someone needs this done.",
                 "goal_type": goal, "goal_target": target, "reward_xp": 30}
          for goal, target in (("kill", "a bandit lookout"), ("obtain", "a lost ledger"), ("talk", "a stranded merchant"))}
READS = (("go to ", "travel", "destination"), ("attack ", "attack", "target"), ("take the ", "take", "item"),
         ("talk to ", "talk", "target"))


class Script:
    """Stands in for the model while a scenario is played offline. It reads each input the way the
    scenario's own "mock" says, builds a plain scene, hands out the given quest and narrates plainly
    (keeping the player's quoted words, as the real narrator must)."""
    def __init__(self, scn, quest=None):
        self.reads = {s["input"]: s.get("mock", {}) for s in scn["turns"] if "input" in s}
        self.quest = quest

    def json_chat(self, msgs, schema, **k):
        if schema is engine.ACTION_SCHEMA:
            text = msgs[1]["content"]
            read = self.reads.get(text) or next(({"kind": kind, field: text[len(start):]}
                                                 for start, kind, field in READS if text.startswith(start)), {})
            return {"kind": "unclear", "target": "none", "item": "none", "stat": "str", "difficulty": "medium",
                    "destination": "", "summary": text, "skill": "none", "new_name": "none", **read}
        if schema is scene.SCENE_SCHEMA:
            return {"summary": "A quiet place with nothing remarkable about it.", "features": ["a worn signpost"],
                    "items": [], "npcs": [], "exits": [{"label": "the road back", "leads_to": "The road"}], "shop": "none"}
        if schema is engine.QUEST_SCHEMA:
            return self.quest
        return {"violations": []}

    def generate(self, msgs, **k):
        if msgs[0]["content"].startswith(engine.THOUGHT_PROMPT[:40]):
            return "This one seems honest enough to me."
        said = re.findall(r'"[^"]*"', re.search(r"PLAYER ATTEMPT: (.*)", msgs[1]["content"]).group(1))
        return ("You say " + " ".join(said) + " " if said else "") + "You stand where you are, and the moment holds still."


class PlaytestTests(unittest.TestCase):
    def setUp(self):
        self.real = (llm.json_chat, llm.generate, llm.check, config.AUDIT)
        self.model, self.ctx = config.MODEL, config.NUM_CTX
        config.AUDIT = "rules"
        llm.check = lambda: None

    def tearDown(self):
        llm.json_chat, llm.generate, llm.check, config.AUDIT = self.real

    def play(self, scn, quest=None, seed=1):
        script = Script(scn, quest)
        llm.json_chat, llm.generate = script.json_chat, script.generate
        return playtest.run_scenario(scn, seed, out=lambda s: None)

    def test_every_scenario_plays_offline_and_meets_its_own_checks(self):
        found = playtest.scenarios()
        self.assertGreaterEqual(len(found), 10)
        for scn in found:
            for goal in (QUESTS if scn["name"] == "07-quest" else ["kill"]):       # the quest scenario: every kind of job
                turns = self.play(scn, QUESTS[goal])
                self.assertGreaterEqual(len(turns), 2, scn["name"])
                self.assertEqual([(t["i"], t["input"], t["failed"]) for t in turns if t["failed"]], [], f"{scn['name']} ({goal})")
                self.assertEqual(turns[0]["input"], engine.OPENING)
                self.assertTrue(all(t["outcome"] != "error" for t in turns), scn["name"])
        gaps = [t["gaps"] for t in self.play(next(s for s in found if s["name"] == "09-predator")) if t["gaps"]]
        self.assertEqual(len(gaps), 1)                                             # the Predator rule is not built yet
        self.assertIn("Phase 6", gaps[0][0])

    def test_the_engine_decides_exactly_what_the_golden_file_says(self):
        """Every scenario, offline, must give the same engine lines, clock, place and HP as the recording in
        tests/golden_engine.json. A refactor must not change it. When a rule changes on purpose, record it
        again with SGM_UPDATE_GOLDEN=1 and read the diff before committing."""
        got = {}
        for scn in playtest.scenarios():
            for goal in (QUESTS if scn["name"] == "07-quest" else ["kill"]):
                got[f"{scn['name']} ({goal})"] = [[t["input"], t["outcome"], t["minutes"], t["location"], t["hp"], t["engine"]]
                                                 for t in self.play(scn, QUESTS[goal])]
        path = ROOT / "tests" / "golden_engine.json"
        if os.environ.get("SGM_UPDATE_GOLDEN"):
            path.write_text(json.dumps(got, indent=1, ensure_ascii=False) + "\n")
        want = json.loads(path.read_text())
        self.assertEqual(sorted(got), sorted(want))
        for name in got:
            self.assertEqual(got[name], want[name], name)

    def test_the_dice_are_seeded_so_a_scenario_repeats(self):
        fight = next(s for s in playtest.scenarios() if s["name"] == "06-fight-and-loot")
        first, again, other = self.play(fight), self.play(fight), self.play(fight, seed=2)
        self.assertEqual([t["engine"] for t in first], [t["engine"] for t in again])
        self.assertNotEqual([t["engine"] for t in first], [t["engine"] for t in other])
        self.assertIn("a gray wolf is DEFEATED", "\n".join(first[-2]["engine"]))
        self.assertEqual(first[-1]["input"], "take the fang")

    def test_a_missed_check_is_reported_in_words(self):
        cave = json.loads(json.dumps(next(s for s in playtest.scenarios() if s["name"] == "01-bare-noun")))
        cave["turns"] = [
            {"input": "take the sword", "mock": {"kind": "take", "item": "sword"},
             "expect": {"outcome": "narrated", "has_items": ["sword"], "minutes": 1, "mood": "happy"}},
            {"input": "look around", "mock": {"kind": "look"}, "until": "DEFEATED", "max": 2, "expect": {"kind": "look"}},
            {"input": "sword", "mock": {"kind": "unclear"}, "gap": "Phase 99", "expect": {"outcome": "narrated"}}]
        turns = self.play(cave)
        take = turns[1]["failed"]
        self.assertIn("outcome: wanted 'narrated', got 'refused'", take)
        self.assertTrue(any(f.startswith("has_items: wanted ['sword']") for f in take))
        self.assertIn("minutes: wanted 1, got 0", take)
        self.assertTrue(any("there is no check called 'mood'" in f for f in take))
        self.assertEqual(len(turns), 5)                                            # opening, take, look twice, sword
        self.assertEqual(turns[3]["failed"], ["never reached 'DEFEATED' in 2 tries"])
        self.assertEqual((turns[4]["failed"], len(turns[4]["gaps"])), ([], 1))     # a known gap is listed, not counted
        self.assertTrue(turns[4]["gaps"][0].startswith("Phase 99: outcome"))

    def test_the_players_saves_and_settings_are_never_touched(self):
        config.SAVE_DIR.mkdir(parents=True, exist_ok=True)
        mine = config.SAVE_DIR / "slot1.db"
        mine.write_bytes(b"my real save")
        before = (config.SAVE_DIR, config.ONLINE_LOOKUP, config.SEED, config.DEBUG)
        self.play(playtest.scenarios(["01"])[0])
        self.assertEqual(mine.read_bytes(), b"my real save")
        self.assertEqual((config.SAVE_DIR, config.ONLINE_LOOKUP, config.SEED, config.DEBUG), before)
        mine.unlink()

    def test_the_gold_set_is_scored_the_way_a_turn_reads_it(self):
        gold = json.loads(playtest.GOLD.read_text())
        self.assertGreaterEqual(len(gold["inputs"]), 50)
        for g in gold["inputs"]:
            self.assertIn(g["in"], gold["contexts"])
            for kind in (g["kind"] if isinstance(g["kind"], list) else [g["kind"]]):
                self.assertIn(kind, engine.KINDS, g["text"])
        answers = {"attack the beast": {"kind": "attack", "target": "a lone wild beast"},
                   "kill the serpent": {"kind": "attack", "target": "a lone wild beast"},      # the wrong one
                   "defend": {"kind": "check"},                                                 # the wrong kind
                   "Raphael, where am i?": {"kind": "talk", "target": "none"}}                 # the engine makes it insight
        script = Script({"turns": [{"input": k, "mock": v} for k, v in answers.items()]})
        llm.json_chat = script.json_chat
        mini = dict(gold, inputs=[g for g in gold["inputs"] if g["text"] in answers])
        got = {r["text"]: r for r in playtest.score_gold(mini, out=lambda s: None)}
        self.assertEqual(len(got), 4)
        self.assertTrue(got["attack the beast"]["ok"])
        self.assertEqual((got["kill the serpent"]["kind_ok"], got["kill the serpent"]["missed"], got["kill the serpent"]["ok"]),
                         (True, ["about"], False))
        self.assertEqual((got["defend"]["kind_ok"], got["defend"]["got"]), (False, "check"))
        self.assertEqual((got["Raphael, where am i?"]["got"], got["Raphael, where am i?"]["ok"]), ("insight", True))

    def test_a_run_writes_the_report_and_playing_again_replaces_the_old_turns(self):
        out = Path(tempfile.mkdtemp())
        scn = playtest.scenarios(["01"])[0]
        script = Script(scn)
        llm.json_chat, llm.generate = script.json_chat, script.generate
        said = []
        path, failed = playtest.run(["01"], out_dir=out, gold=False, out=said.append)
        self.assertEqual((failed, path.suffix), (0, ".md"))
        text = path.read_text()
        for part in ("# Playtest:", "## Headline", "| Failed checks | 0 |", "| 01-bare-noun | 4 | 0 |", "(clean)"):
            self.assertIn(part, text)
        self.assertNotIn("—", text)
        self.assertTrue(any("Report:" in s for s in said))
        playtest.run(["01"], out_dir=out, gold=False, out=lambda s: None)
        lines = [json.loads(l) for l in path.with_suffix(".jsonl").read_text().splitlines()]
        self.assertEqual(len([r for r in lines if r["type"] == "turn"]), 8)          # both runs are kept in the file
        kept = playtest.read_records(path.with_suffix(".jsonl"))
        self.assertEqual(len([r for r in kept if r["type"] == "turn"]), 4)           # the report uses the newest
        self.assertEqual(len([r for r in kept if r["type"] == "run"]), 1)
        after, _ = playtest.run(["01"], out_dir=out, gold=False, out=lambda s: None, label="After the Fix!")
        self.assertEqual(after.name, path.name.replace(".md", "-after-the-fix.md"))      # its own report, the old one kept
        self.assertEqual(len([r for r in playtest.read_records(path.with_suffix(".jsonl")) if r["type"] == "turn"]), 4)
        self.assertEqual((config.MODEL, config.NUM_CTX), (self.model, self.ctx))     # --model and --ctx never stick

    def test_the_report_shows_prompt_sizes_time_and_what_was_cut(self):
        call = lambda label, secs, chars, tokens: {"label": label, "seconds": secs, "prompt_chars": chars, "prompt_tokens": tokens,
                                                   "tokens_per_second": 31.0, "num_ctx": 12288, "ok": True}
        turn = lambda i, calls, **kw: {"type": "turn", "run": "r", "scenario": "05-city", "i": i, "input": "look around",
                                       "outcome": "narrated", "action": {"kind": "look"}, "engine": ["[LOOK] The character looks."],
                                       "narration": "You look. A group of students walks past.", "drafts": [{"problems": []}],
                                       "removed": 0, "fallback": False, "seconds": sum(c["seconds"] for c in calls), "calls": calls,
                                       "steps": {c["label"]: c["seconds"] for c in calls}, "prompt_tokens": calls[-1]["prompt_tokens"],
                                       "cut": False, "no_room": False, "minutes": 1, "location": "X", "hp": 9,
                                       "inventions": [], "failed": [], "gaps": [], **kw}
        recs = [{"type": "run", "run": "r", "date": "2026-11-15", "version": "0.10.0", "model": "hf.co/x/Wayfarer:Q3", "director": "d",
                 "num_ctx": 12288, "seed": 1, "temperature": 0.8, "card_budget": 30758, "ollama": {"size_gb": 7.1, "gpu_percent": 97}},
                turn(0, [call("Reading your action", 3.0, 5000, 1100), call("Narrating", 7.0, 36000, 9000)],
                     inventions=[["A group of students walks past.", "group"]], drafts=[{"problems": ["invented name: Zorg", "invented people or place: 'students' is not in the SCENE"]}, {"problems": []}]),
                turn(1, [call("Reading your action", 2.0, 5000, 1100), call("Narrating", 5.0, 99000, 6147)], cut=True,
                     failed=["kind: wanted 'look', got 'talk'"]),
                {"type": "gold", "run": "r", "i": 0, "in": "cave", "text": "atack beast", "want": ["attack"], "got": "check",
                 "kind_ok": False, "missed": [], "ok": False, "seconds": 2.5, "action": {"kind": "check"}, "calls": []}]
        text = playtest.report(recs)
        for part in ("# Playtest: Wayfarer:Q3 at 12,288 context (2026-11-15)", "7.1 GB loaded, 97% on the GPU",
                     "| Failed checks | 1 |", "| Average narrated turn | 8.5 s (reading the action 2.5 s, narrating 6.0 s) |",
                     "| Slowest step | narrating: 6.0 s on average, 7.0 s at worst |",
                     "largest 9,000 of 12,288 (73%)", "| Prompts cut off by Ollama | 1 turns |", "| Narrator speed | 31 tokens a second |",
                     "| Audit | 1 rewrites, 0 sentences deleted, 0 plain-text fallbacks |",
                     "| Caught in drafts | 1 invented people or places, 0 copied old sentences, 0 copied notes, 0 unrolled arrivals |",
                     "| Invented people or places left | 1 sentences in 1 of 2 narrations the player saw |",
                     "0 of 1 action kinds right (0%)",
                     "`05-city` turn 1, `look around` (narrated): kind: wanted 'look', got 'talk'",
                     "`atack beast` (cave): read as **check**, wanted attack", "invented name: Zorg",
                     "“A group of students walks past.” (group)"):
            self.assertIn(part, text)

    def test_debug_shows_the_prompt_size_and_warns_when_it_was_cut(self):
        saved = (config.DEBUG, debuglog._last)
        config.DEBUG = True
        try:
            call = {"label": "Narrating", "prompt_chars": 36000, "prompt_tokens": 9000, "num_ctx": 12288}
            debuglog._last = {"outcome": "narrated", "player_text": "look", "action": {"kind": "look"}, "calls": [call]}
            self.assertIn("Biggest prompt: 9,000 of 12,288 tokens (73% of the context).", debuglog.report())
            debuglog._last["calls"] = [dict(call, prompt_chars=99000, prompt_tokens=6147)]      # 16 characters a token: cut
            self.assertIn("WARNING: it was too long and Ollama cut part of it off", debuglog.report())
            debuglog._last["calls"] = []
            self.assertNotIn("Biggest prompt", debuglog.report())
        finally:
            config.DEBUG, debuglog._last = saved

    def test_possible_inventions_are_what_the_audit_rule_flags(self):
        cave = audit.known_words("A damp cave with a low ceiling", "stone walls", "a shallow pool", "flat stone")
        hits = audit.ungrounded('You step out of your room. A group of students walks past. "My brother is a guard," she says. '
                                "Water drips from the stone walls.", cave)
        self.assertEqual([w for _, w in hits], ["room", "students"])                # spoken words and the scene's own things are fine
        town = cave | audit.known_words("a guild clerk", "a market stall")
        self.assertEqual(audit.ungrounded("The clerk nods beside the market stalls.", town), [])
        self.assertEqual(audit.check("A group of students walks past.", "", cave, cave), [])     # without the scene's words: no rule
        self.assertEqual(len(audit.check("A group of students walks past.", "", cave, cave, (), cave)), 1)


if __name__ == "__main__":
    unittest.main()
