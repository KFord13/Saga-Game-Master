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
from textual.widgets import Button  # noqa: E402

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
    llm.generate = lambda msgs, **k: LONG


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
            await feed(pilot, app, ["1", "0", "Khalil", "0", "0", "0", "0", "0", "0", "", "", "auto",   # slot, world, character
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
        self.assertEqual(first("recr"), ["recruit a weary traveler"])
        app.ctx.update(party=["a weary traveler"])
        self.assertEqual(first("recr"), [])                                    # already with you
        self.assertEqual(first("dism"), ["dismiss a weary traveler"])
        self.assertEqual(first(""), [])

    def test_dialogue_is_set_apart_from_narration(self):
        t = tui.story_text('The goblin grins. "Welcome!" 《Notice. It is lying.》')
        styles = {t.plain[s.start:s.end]: str(s.style) for s in t.spans}
        self.assertEqual(styles['"Welcome!"'], tui.DIALOGUE)
        self.assertEqual(styles["《Notice. It is lying.》"], tui.ADVISOR)
        self.assertEqual(t[:17].spans, [])                                  # the narration part stays plain
        self.assertEqual(str(tui.story_text('He says "Wai')[8:].spans[0].style), tui.DIALOGUE)   # colored while typing

    def test_thoughts_and_the_advisor_thinking_have_their_own_look(self):
        t = tui.story_text("(Gobta thinks: this one smells like the forest.)")
        self.assertEqual(t.plain, "Gobta thinks  this one smells like the forest.")
        self.assertIn(tui.THOUGHT, str(t.spans[-1].style))
        self.assertIn("italic", str(t.spans[-1].style))
        self.assertLess(tui.speed_for("(Gobta thinks: hm.)"), 1)                       # thoughts type slowly
        self.assertLess(tui.speed_for("⟐ Raphael: Thought Acceleration ▸ Analytical Appraisal"), 0.5)
        self.assertGreater(tui.speed_for("《Answer. It is weak.》"), 1)                 # the advisor is mechanical

    def test_the_typewriter_takes_a_beat_after_punctuation(self):
        text = 'You wait. "Hello," she says. Version 3.5 is fine.'
        self.assertEqual(tui.type_step(text, 0, 30), (9, tui.PAUSES["."]))            # stops after "wait."
        self.assertEqual(tui.type_step(text, 9, 30)[0], 17)                             # after "Hello," (inside quotes)
        shown, hold = tui.type_step(text, 29, 15)
        self.assertEqual((shown, hold), (44, 0))                                         # "3.5" is not a sentence end
        self.assertEqual(tui.type_step("Done.", 0, 50), (5, tui.PAUSES["."]))

    def test_big_moments_get_banners(self):
        lines = ["[TRAVEL] Vine goes to Kingdom of Blumund (4h 00m).", "[ATTACK] Vine attacks a wolf: d20(20) -> HIT",
                 "[RESULT] a wolf is DEFEATED.", "[LEVEL UP] Vine is now level 2 (+5 max HP).",
                 "[WORLD VOICE] Rank increased to D."]
        got = tui.event_banners(lines)
        self.assertEqual(got[0], ("KINGDOM OF BLUMUND", "", tui.BLUE, True))           # shown before the story
        self.assertEqual([g[0] for g in got[1:]], ["VICTORY", "LEVEL UP"])              # at most three
        self.assertEqual(tui.event_banners(["[LOOK] The character takes in their surroundings."]), [])
        plain = tui.banner_text("LEVEL UP", "level 2", tui.GREEN)
        shimmer = tui.banner_text("LEVEL UP", "level 2", tui.GREEN, glow_at=6)
        self.assertEqual(plain.plain, shimmer.plain)
        self.assertNotEqual(str(plain.spans[6].style), str(shimmer.spans[6].style))     # the glow passes over it

    async def test_the_hp_bar_moves_and_flashes_when_hp_changes(self):
        st = {"player": {"name": "Vine", "race": "Goblin", "level": 1, "hp": 12, "max_hp": 12, "power": 1100,
                         "tier": 1, "coins": 0}, "location": "Wild", "clock": 480, "quests": []}
        app = tui.SGMApp(runner=lambda: input("> "))
        app.typewriter = True
        async with app.run_test(size=(90, 30)) as pilot:
            app.show_status(st, {})
            self.assertIsNone(app._hp_anim)                                                # nothing to animate yet
            app.show_status({**st, "player": {**st["player"], "hp": 3}}, {})
            self.assertEqual((app._hp_anim["from"], app._hp_anim["to"], app._hp_anim["flash"]), (1.0, 0.25, tui.RED))
            for _ in range(40):
                await pilot.pause(0.05)
                if app._hp_anim is None:
                    break
            self.assertIsNone(app._hp_anim)                                                # it settles
            self.assertIn("3/12", app.status_text)

    async def test_settings_panel_changes_the_model_while_the_game_runs(self):
        saved = (config.MODEL, config.DIRECTOR_MODEL, config.NUM_CTX, llm.list_models, llm.warm, llm.unload)
        llm.list_models = lambda: ["model-a:7b", "model-b:12b"]
        llm.warm = llm.unload = lambda m: None
        config.MODEL = config.DIRECTOR_MODEL = "model-a:7b"
        app = tui.SGMApp(runner=lambda: input("> "))
        try:
            async with app.run_test(size=(90, 40)) as pilot:
                await pilot.press("f2")
                self.assertTrue(app._settings_open())
                app.query_one("#set_model").value = "model-b:12b"
                app.query_one("#set_ctx").value = "8192"
                app.query_one("#set_apply", Button).press()
                for _ in range(100):
                    await pilot.pause(0.05)
                    if config.MODEL == "model-b:12b":
                        break
                self.assertEqual((config.MODEL, config.DIRECTOR_MODEL, config.NUM_CTX), ("model-b:12b", "model-b:12b", 8192))
                self.assertFalse(app._settings_open())
                await pilot.pause(0.2)
                self.assertIn("model-b:12b", str(app.query_one("#meta").render()))     # the footer shows it
                for _ in range(100):                                                       # typing /settings opens it too
                    if app.waiting:
                        break
                    await pilot.pause(0.05)
                app.query_one("#entry").value = "/sett"                           # picked from autocomplete
                await pilot.pause(0.1)
                await pilot.press("down", "enter")
                self.assertTrue(app._settings_open())
                await pilot.press("escape")
                self.assertFalse(app._settings_open())
        finally:
            config.MODEL, config.DIRECTOR_MODEL = saved[:2]
            config.set_context(saved[2])
            llm.list_models, llm.warm, llm.unload = saved[3:]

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

    async def test_numbered_choices_become_an_arrow_key_menu(self):
        got = []

        def runner():
            print("\nPick a race.")
            for i, name in enumerate(["Goblin", "Slime", "Orc"]):
                print(f"{i}) {name}: a {name.lower()}")
            print("Enter) skip")
            got.append(input("Enter the number of your choice: "))
            print("\nPick a class.")
            print("0) Mage\n1) Priest")
            got.append(input("Enter the number of your choice: "))
            got.append(input("> "))                                   # the main prompt never gets a menu

        async def wait():
            for _ in range(100):
                if app.waiting:
                    return
                await pilot.pause(0.05)

        app = tui.SGMApp(runner)
        async with app.run_test(size=(60, 24)) as pilot:
            await wait()
            self.assertEqual(app.menu["title"], "Pick a race.")
            self.assertEqual(app.menu["opts"][1], ("1", "Slime", "a slime"))
            await pilot.press("down", "enter")                        # arrows choose, Enter picks
            await pilot.pause(0.2)
            await wait()
            self.assertIn("Slime", "\n".join(str(w.render()) for w in app.query(".echo")))   # the choice, by name
            await pilot.press("1", "enter")                           # typing the number still works
            await pilot.pause(0.2)
            await wait()
            self.assertIsNone(app.menu)
            await pilot.press("x", "enter")
            await pilot.pause(0.3)
        self.assertEqual(got, ["1", "1", "x"])
        self.assertIn("2) Orc: a orc", "\n".join(app.transcript))                 # still in the transcript

    def test_roll_outcomes_and_odds_stand_out(self):
        app = tui.SGMApp(lambda: None)
        t = app._engine_text(["[CHECK] DEX check (medium, DC 15, 50% chance): d20(17) +2 STAT = 19 -> SUCCESS",
                              "[ATTACK] Vine attacks a wolf (40% to hit): d20(3) = 5 vs AC 12 -> MISS"])
        styles = {t.plain[s.start:s.end]: str(s.style) for s in t.spans}
        self.assertEqual(styles["SUCCESS"], f"bold {tui.GREEN}")
        self.assertEqual(styles["MISS"], f"bold {tui.RED}")
        self.assertEqual(styles["50% chance"], tui.YELLOW)
        self.assertEqual(tui.gradient([tui.RED, tui.GREEN], 0), tui.RED)
        self.assertEqual(tui.gradient([tui.RED, tui.YELLOW, tui.GREEN], 1), tui.GREEN)
        label = "Narrating…"
        a, b = tui.glow(label, tui.ACCENT, 2), tui.glow(label, tui.ACCENT, 8)
        self.assertEqual(a.plain, label)
        self.assertNotEqual(str(a.spans[2].style), str(b.spans[2].style))              # the shimmer moves

    def test_fighting_and_gear_in_the_suggestions(self):
        app = self.make_ctx_app()
        first = lambda v: [s for s, _ in app.suggestions_for(v)]
        self.assertEqual(first("def"), [])                                             # nothing hostile here
        app.ctx.update(hostile=True, gear=["iron sword", "leather armor"], equipped=["leather armor"])
        self.assertEqual(first("def"), ["defend"])
        self.assertEqual(first("equ"), ["equip the iron sword"])
        self.assertEqual(first("uneq"), ["unequip the leather armor"])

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
