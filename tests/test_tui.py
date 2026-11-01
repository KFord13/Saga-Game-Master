"""Tests for the full-screen app. Offline: the model is faked. Needs the 'textual' package."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp())
shutil.copytree(ROOT / "worlds", TMP / "worlds")
os.environ.setdefault("SGM_WORLDS_DIR", str(TMP / "worlds"))
os.environ["SGM_SAVE_DIR"] = str(TMP / "saves")      # never the real saves: this file deletes slots
os.environ["SGM_DEBUG"] = "0"
sys.path.insert(0, str(ROOT))

from sgm import audit, config, db, engine, llm, scene, tui, ui  # noqa: E402

CAVE = {"summary": "A damp cave with a low ceiling.", "features": ["stone walls"],
        "items": [{"name": "flat stone", "desc": "a smooth stone", "hidden": False}],
        "npcs": [], "exits": [{"label": "tunnel north", "leads_to": "Deeper tunnel"}]}
LONG = ("You stand in a damp cave, and the longer you look the more the low ceiling seems to press down, "
        "while a thin trickle of water finds its way along the stone walls and gathers in a shallow pool.")


def fake_model(actions):
    def json_chat(msgs, schema, **k):
        if schema is engine.ACTION_SCHEMA:
            return actions.pop(0)
        if schema is scene.SCENE_SCHEMA:
            return json.loads(json.dumps(CAVE))
        return {"violations": []}
    llm.check = lambda: None
    llm.json_chat = json_chat
    llm.generate = lambda msgs: LONG


async def feed(pilot, app, answers):
    for a in answers:
        for _ in range(600):
            if app.waiting:
                break
            await pilot.pause(0.05)
        else:
            raise AssertionError(f"the game never asked for input before {a!r}; transcript: {app.transcript[-5:]}")
        app.query_one("#entry").value = a
        await pilot.press("enter")


class TuiTests(unittest.IsolatedAsyncioTestCase):
    async def test_full_game_session_in_a_narrow_window(self):
        config.AUDIT = "rules"
        for n in range(1, config.SLOTS + 1):     # other test files may have left saves behind
            db.delete_slot(n)
        fake_model([{"kind": "look", "target": "none", "item": "none", "stat": "wis", "difficulty": "easy",
                     "destination": "", "summary": "look"}])
        app = tui.SGMApp()
        async with app.run_test(size=(50, 40)) as pilot:
            await feed(pilot, app, ["1", "0", "Khalil", "0", "0", "0", "0", "0", "", "", "auto",   # slot, world, character
                                    "look around", "/inventory", "/quit"])
            for _ in range(100):
                await pilot.pause(0.05)
            text = "\n".join(app.transcript)
            self.assertIn("CHARACTER CREATION", text)          # menus from the unchanged game code
            self.assertIn("> look around", text)               # what the player typed is echoed
            self.assertIn("damp cave", text)                   # narration arrived
            self.assertIn("[LOOK]", text)                      # engine panel arrived
            self.assertIn("INVENTORY", text)                   # slash commands work
            self.assertIn("Khalil", app.status_text)           # status bar updated
            self.assertIn("HP", app.status_text)
            # nothing is wider than the 50 column window, and long text really wrapped
            for w in app.query(".body"):
                self.assertLessEqual(w.region.right, 50)
            await pilot.pause(0.2)

    # ---------------- v0.5: autocomplete ----------------
    def make_ctx_app(self):
        app = tui.SGMApp(lambda: None)
        app.ctx.update(items=["flat stone", "torn map"], npcs=["a weary traveler"],
                       exits=["north to the Entertainment District"], inventory=["coin pouch"],
                       cards=["Rimuru", "Rimuru Abilities II", "Shion"])
        return app

    def test_suggestions(self):
        app = self.make_ctx_app()
        first = lambda v: [s for s, _ in app.suggestions_for(v)]
        self.assertIn("/stats", first("/st"))
        self.assertIn("/card ", first("/ca"))                       # commands that need a name keep a space
        self.assertEqual(first("/card rim")[0], "/card Rimuru")
        got = first("ta")
        self.assertIn("take the flat stone", got)
        self.assertIn("talk to a weary traveler", got)
        self.assertNotIn("attack a weary traveler", got)              # "ta" inside a word is not a match
        self.assertEqual(first("go n"), ["go north to the Entertainment District"])
        self.assertEqual(first("hel"), ["help a weary traveler"])
        self.assertIn("use the coin pouch", first("use"))
        self.assertEqual(first("buy"), [])                                 # nothing for sale here
        app.ctx.update(wares=["healing potion"], sellable=["fang"])
        self.assertIn("buy the healing potion", first("buy"))
        self.assertIn("sell the fang", first("sell"))
        app.ctx.update(evolve=["Hobgoblin"])
        self.assertEqual(first("evo"), ["evolve into Hobgoblin"])
        self.assertEqual(first(""), [])

    async def test_tab_completes_and_enter_runs_the_highlighted_choice(self):
        got = []

        def runner():
            got.append(input("> "))
            got.append(input("> "))

        app = tui.SGMApp(runner)
        async with app.run_test(size=(80, 24)) as pilot:
            for _ in range(100):
                if app.waiting:
                    break
                await pilot.pause(0.05)
            app.ctx.update(items=["flat stone"], npcs=["a weary traveler"], exits=[], inventory=[], cards=[])
            await pilot.press("t", "a", "k")
            await pilot.press("tab")
            self.assertEqual(app.query_one("#entry").value, "take the flat stone")
            await pilot.press("enter")
            for _ in range(100):
                if app.waiting:
                    break
                await pilot.pause(0.05)
            await pilot.press("t", "a")
            await pilot.press("down")                                 # choose the second suggestion explicitly
            chosen = app.sugg[app.sel][0]
            await pilot.press("enter")
            await pilot.pause(0.3)
        self.assertEqual(got, ["take the flat stone", chosen])

    async def test_dice_come_before_the_story_and_the_story_finishes_typing(self):
        def runner():
            state = {"player": {"name": "Vine", "race": "Human", "level": 1, "hp": 10, "max_hp": 13, "tier": 0,
                                "power": 0, "inventory": []}, "location": "Wild", "clock": 0, "scene": None}
            ui.status_bar(state, {"power": {}})
            print("You swing and miss. The wolf circles.")
            ui.engine_block(["[ATTACK] Vine attacks wolf: d20(3) +2 STR = 5 vs AC 12 -> MISS"])
            input("> ")

        app = tui.SGMApp(runner)
        async with app.run_test(size=(80, 24)) as pilot:
            for _ in range(200):
                if app.waiting and not app._typing and not app._queue:
                    break
                await pilot.pause(0.05)
            await pilot.pause(0.8)                                    # let the dice finish rolling
            rows = list(app.query_one("#log").children)
            kinds = ["engine" if "engine" in r.classes else "story" if "row" in r.classes else "other" for r in rows]
            self.assertLess(kinds.index("engine"), kinds.index("story"))
            texts = " ".join(str(getattr(w, "visual", "")) for w in app.query(".body"))
            self.assertIn("The wolf circles.", "\n".join(app.transcript))
            self.assertNotIn("rolling...", str(app._engine_text(["[ATTACK] d20(3) +2 = 5 -> MISS"])))
            await pilot.press("ctrl+q")

    async def test_loading_line_shows_live_token_count(self):
        go = __import__("threading").Event()

        def runner():
            ui.progress("Narrating", 0, 450)
            ui.progress("Narrating", 120, 450)
            go.wait(3)

        app = tui.SGMApp(runner)
        async with app.run_test(size=(100, 20)) as pilot:
            await pilot.pause(0.5)
            self.assertIn("Narrating", app.activity_text)
            self.assertIn("120 tokens", app.activity_text)
            go.set()
            await pilot.press("ctrl+q")

    async def test_no_scrollbar(self):
        app = tui.SGMApp(lambda: input("> "))
        async with app.run_test(size=(60, 20)) as pilot:
            self.assertEqual(app.query_one("#log").styles.scrollbar_size_vertical, 0)
            await pilot.press("ctrl+q")

    async def test_busy_game_keeps_typed_text_and_ignores_enter(self):
        seen = []

        def runner():
            seen.append(input("Name? "))
            seen.append(input("Age? "))

        app = tui.SGMApp(runner)
        async with app.run_test(size=(60, 20)) as pilot:
            await feed(pilot, app, ["Ada", "36"])
            await pilot.pause(0.3)
        self.assertEqual(seen, ["Ada", "36"])

    async def test_crash_is_shown_not_swallowed(self):
        def runner():
            raise ValueError("boom")

        app = tui.SGMApp(runner)
        async with app.run_test(size=(60, 20)) as pilot:
            for _ in range(60):
                await pilot.pause(0.05)
            self.assertIn("boom", "\n".join(app.transcript))
            self.assertIn("has stopped", "\n".join(app.transcript))

    async def test_quit_unblocks_a_waiting_game(self):
        done = []

        def runner():
            try:
                input("Name? ")
            except EOFError:
                done.append("eof")

        app = tui.SGMApp(runner)
        async with app.run_test(size=(60, 20)) as pilot:
            for _ in range(100):
                if app.waiting:
                    break
                await pilot.pause(0.05)
            await pilot.press("ctrl+q")
            await pilot.pause(0.3)
        self.assertEqual(done, ["eof"])


if __name__ == "__main__":
    unittest.main()
