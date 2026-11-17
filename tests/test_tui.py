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
os.environ["SGM_THEME_FILE"] = str(TMP / "omarchy" / "theme" / "colors.toml")   # never this machine's theme
sys.path.insert(0, str(ROOT))

from sgm import audit, config, db, engine, llm, scene, theme, tui, ui  # noqa: E402
from textual.widgets import Button  # noqa: E402

# Set it on config itself: another test file may have imported config already, and then the environment
# variable above comes too late. (It did once, and these tests wrote to and deleted the real Omarchy theme.)
config.THEME_FILE = TMP / "omarchy" / "theme" / "colors.toml"

# Two Omarchy themes (the colors.toml format): one of grays only, one with colors.
ASH = ('mode = "dark"\naccent = "#626262"\nbackground = "#121212"\nforeground = "#e0e0e0"\nbright_foreground = "#fafafa"\n'
       'red = "#8a8a8a"\nyellow = "#9e9e9e"\ngreen = "#767676"\ncyan = "#767676"\nblue = "#626262"\nmagenta = "#8a8a8a"\n')
NIGHT = ('accent = "#7aa2f7"\nbackground = "#1a1b26"\nforeground = "#a9b1d6"\nred = "#f7768e"\nyellow = "#e0af68"\n'
         'green = "#9ece6a"\ncyan = "#7dcfff"\nblue = "#7aa2f7"\nmagenta = "#bb9af7"\n')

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
        self.assertEqual(got[0], ("KINGDOM OF BLUMUND", "", "BLUE", True, None))       # shown before the story, in the BLUE role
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

    def test_big_moments_have_their_pictures(self):
        got = tui.event_banners(["[WORLD VOICE] Name acquired: Kirin.", "[WORLD VOICE] Evolution complete. Race: Goblin -> Hobgoblin.",
                                 "[ATTACK] Vine attacks a wolf (95% to hit): d20(20) -> CRITICAL HIT | damage 9"])
        self.assertEqual([(g[0], g[1], g[4]) for g in got], [("NAMED", "Kirin", "named"),
                                                           ("EVOLUTION", "Goblin  ──►  Hobgoblin", "evolution"),
                                                           ("CRITICAL HIT", "", "critical")])
        still = tui.banner_text("EVOLUTION", "Goblin  ──►  Hobgoblin", tui.VIOLET, pic="evolution")
        self.assertIn("E V O L U T I O N", still.plain)
        rows = [r for r in still.plain.split("\n") if r.strip()][:4]
        self.assertEqual(len({len(r) for r in rows}), 1)                                 # padded: it stays straight when centered
        twinkle = tui.banner_text("EVOLUTION", "x", tui.VIOLET, pic="evolution", frame=3)
        self.assertNotEqual(still.plain, twinkle.plain)                                  # the sparkles move
        self.assertTrue(tui.SHAKE.search("[RESULT] Vine has FALLEN."))

    async def test_a_new_place_shows_its_picture_once(self):
        def runner():
            state = {"player": {"name": "Vine", "race": "Human", "level": 1, "hp": 10, "max_hp": 13, "tier": 0,
                                "power": 0, "inventory": []}, "location": "The Great Jura Forest", "clock": 0,
                     "scene": {"summary": "Tall trees.", "features": []}}
            for _ in range(2):                                        # two turns in the same place
                ui.status_bar(state, {"power": {}})
                print("You look around.")
                ui.engine_block(["[LOOK] The character takes in their surroundings."])
            input("> ")

        app = tui.SGMApp(runner)
        app.typewriter = False
        async with app.run_test(size=(80, 40)) as pilot:
            for _ in range(200):
                if app.waiting and not app._queue:
                    break
                await pilot.pause(0.05)
            pics = list(app.query(".place-art"))
            self.assertEqual(len(pics), 1)
            self.assertIn("/\\", str(pics[0].visual))                                  # the forest's trees
            titles = [str(w.visual) for w in app.query(".event")]
            self.assertTrue(any("THE GREAT JURA FOREST" in t for t in titles))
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

    # ---------------- v0.10: the colors follow the Omarchy theme ----------------
    def use_theme(self, text):
        """Write an Omarchy theme where the app looks for one; put everything back after the test."""
        if not config.THEME_FILE.is_relative_to(TMP):          # never the machine's real theme, whatever happens
            self.fail(f"refusing to write a test theme outside the temp folder: {config.THEME_FILE}")
        config.THEME_FILE.parent.mkdir(parents=True, exist_ok=True)
        config.THEME_FILE.write_text(text)
        (config.THEME_FILE.parent.parent / "theme.name").write_text("tokyo-night\n")
        self.addCleanup(tui.set_palette, theme.CLASSIC)
        self.addCleanup(shutil.rmtree, config.THEME_FILE.parent.parent, True)

    def test_without_a_theme_the_colors_are_sgms_own(self):
        self.assertIsNone(theme.load())                                        # no Omarchy theme on this "machine"
        app = tui.SGMApp(lambda: None)
        self.assertEqual((tui.ACCENT, tui.DIM, tui.DIALOGUE), ("#d97757", "#8a8a8a", "#e6c99a"))    # as before 0.10
        self.assertIn("classic", app.colors_label())
        self.use_theme(NIGHT)
        self.assertEqual(theme.load()["ACCENT"], "#7aa2f7")
        saved, config.THEME = config.THEME, "classic"                          # SGM_THEME=classic: never follow
        try:
            self.assertIsNone(theme.load())
        finally:
            config.THEME = saved

    def test_theme_colors_become_roles_you_can_read(self):
        self.use_theme(ASH)
        p = theme.load()
        for role in ("ACCENT", "VIOLET", "BLUE", "GREEN", "YELLOW", "RED", "CYAN", "DIALOGUE", "THOUGHT", "DIM", "TEXT"):
            self.assertGreaterEqual(theme.contrast(p[role], "#121212"), 4.5, role)     # ash's own accent is only 3.1
        self.assertEqual((p["HILITE"], p["DIALOGUE"], p["ADVISOR"]), ("#fafafa", "#fafafa", "italic #fafafa"))   # grays: brighter
        self.assertLess(theme.contrast(p["FAINT"], "#121212"), theme.contrast(p["DIM"], "#121212"))
        self.use_theme(NIGHT)
        p = theme.load()
        self.assertEqual((p["ACCENT"], p["HILITE"], p["RED"]), ("#7aa2f7", "#7aa2f7", "#f7768e"))   # readable already: kept
        self.assertFalse(theme.colorless(p["DIALOGUE"]))
        self.use_theme('background = "#ffffff"\nforeground = "#000000"\nyellow = "#f9e2af"\naccent = "#1e66f5"\n')   # a light theme
        p = theme.load()
        self.assertGreaterEqual(theme.contrast(p["YELLOW"], "#ffffff"), 4.5)           # darkened until it reads
        self.assertLess(theme.contrast(p["PANEL"], "#ffffff"), 1.3)                     # surfaces stay near the background
        self.use_theme('color0 = "#000000"\ncolor7 = "#eeeeee"\ncolor1 = "#ff5555"\n')          # an old theme: only ANSI names
        c = theme.read_colors(config.THEME_FILE)
        self.assertEqual((c["background"], c["foreground"], c["red"]), ("#000000", "#eeeeee", "#ff5555"))
        self.assertEqual(theme.load()["ACCENT"], "#eeeeee")                             # no accent named: the foreground
        self.use_theme("this is not a theme\n")
        self.assertIsNone(theme.load())

    async def test_the_app_follows_a_theme_change_while_it_runs(self):
        self.use_theme(ASH)
        app = tui.SGMApp(runner=lambda: input("> "))
        app.typewriter = False
        async with app.run_test(size=(90, 30)) as pilot:
            self.assertEqual(tui.HILITE, "#fafafa")
            self.assertIn("Tokyo Night (follows your Omarchy theme)", app.colors_label())
            app._render_line('She says "Welcome!"', story=True)
            await pilot.pause(0.1)
            body = list(app.query(".body"))[-1]
            self.assertEqual(str(body.content.spans[0].style), "#fafafa")
            entry_border = lambda: app.query_one("#entry").styles.border_top[1].hex.lower()
            self.assertEqual(entry_border(), tui.ACCENT)
            config.THEME_FILE.write_text(NIGHT)                    # the player switches the Omarchy theme
            app._theme_tick()
            await pilot.pause(0.1)
            self.assertEqual(tui.ACCENT, "#7aa2f7")
            self.assertEqual(str(body.content.spans[0].style), tui.DIALOGUE)       # a line already on screen is redrawn
            self.assertFalse(theme.colorless(tui.DIALOGUE))
            self.assertEqual(entry_border(), "#7aa2f7")                              # and so are the styles
            config.THEME_FILE.unlink()                             # Omarchy swaps the folder: for a moment there is no file
            app._theme_tick()
            self.assertEqual(tui.ACCENT, "#7aa2f7")                                  # nothing flickers back
            await pilot.press("ctrl+q")

    async def test_the_terminals_own_background_shows_and_the_version_is_the_projects(self):
        import tomllib
        version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
        self.assertEqual(config.VERSION, version)                  # one place to change it: pyproject.toml
        app = tui.SGMApp(runner=lambda: input("> "))
        async with app.run_test(size=(60, 20)) as pilot:
            self.assertIn(f"v{version}", app.query_one("#status").content.plain)
            self.assertTrue(app.native_ansi_color)                 # Textual does not paint its own background
            self.assertEqual(app.theme, "ansi-dark")
            self.use_theme('background = "#ffffff"\nforeground = "#000000"\n')
            app._theme_tick()
            await pilot.pause(0.1)
            self.assertEqual(app.theme, "ansi-light")              # a light Omarchy theme: the light variant
            await pilot.press("ctrl+q")

    # ---------------- v0.11: Do and Say modes ----------------
    async def test_say_mode_speaks_what_you_type(self):
        got = []

        def runner():
            for _ in range(3):
                got.append(input("> "))

        app = tui.SGMApp(runner)
        async with app.run_test(size=(110, 24)) as pilot:
            entry = app.query_one("#entry")

            async def send(text):
                for _ in range(100):
                    if app.waiting:
                        break
                    await pilot.pause(0.05)
                entry.value = text
                await pilot.press("enter")
                await pilot.pause(0.1)

            for _ in range(100):
                if app.waiting:
                    break
                await pilot.pause(0.05)
            self.assertEqual((app.mode, entry.border_title), ("do", "do"))
            await pilot.press("ctrl+t")
            self.assertEqual((app.mode, entry.border_title), ("say", "say"))
            self.assertTrue(entry.has_class("say"))
            self.assertIn("ctrl+t do", app.query_one("#keys").content.plain)                   # the footer says how back
            app.ctx.update(npcs=["a guild clerk"])
            app._update_suggestions("ta")
            self.assertEqual(app.sugg, [])                                                      # speaking: no "talk to..." offers
            app._update_suggestions("/st")
            self.assertIn("/stats", [s for s, _ in app.sugg])                                   # commands still complete
            await send("Where is the guild?")
            await send("/stats")                                                                # commands are never spoken
            await pilot.press("ctrl+t")
            await send("look around")
        self.assertEqual(got, ['say "Where is the guild?"', "/stats", "look around"])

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
