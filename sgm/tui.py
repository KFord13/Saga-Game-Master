"""SGM as a full-screen terminal app (built with Textual).

The game itself runs unchanged in a background thread and thinks it is talking to an ordinary
terminal. This module catches what it prints and what it asks for, and shows it properly:
a status bar, a story that wraps and re-wraps on resize, autocomplete for commands and for the
actions possible right now, a live loading line that proves the model is working, dice that roll
on screen, and story text that types itself out."""
import collections
import contextlib
import queue
import random
import re
import sys
import threading
import time
import traceback

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, Input, Select, Static

from . import art, config, theme, ui, world
from .theme import blend

# The color roles (theme.py lists them). These are NOT constants: set_palette() rebinds them when the
# theme changes. Everything here reads them when it draws, so what is drawn afterwards has the new colors.
ACCENT = HILITE = VIOLET = BLUE = GREEN = YELLOW = RED = CYAN = DIALOGUE = ADVISOR = THOUGHT = ""
BRIGHT = TEXT = SOFT = DIM = HINT = FAINT = PANEL = BAR_BG = TRACK = LINE = BORDER = ""
TAG_ROLES = {
    "ATTACK": "RED", "COUNTER": "RED", "THREAT": "RED", "ENCOUNTER": "YELLOW", "CHECK": "YELLOW", "SEARCH": "YELLOW",
    "RESULT": "SOFT", "LOOT": "GREEN", "TAKE": "GREEN", "DROP": "GREEN", "USE": "GREEN", "XP": "GREEN", "LEVEL UP": "GREEN",
    "BUY": "YELLOW", "SELL": "YELLOW", "TRADE": "YELLOW",
    "TRAVEL": "BLUE", "REST": "BLUE", "TALK": "BLUE", "HELP": "BLUE", "LOOK": "BLUE", "SCENE": "BLUE", "ACTION": "BLUE",
    "QUEST": "CYAN", "QUEST COMPLETE": "CYAN", "WORLD VOICE": "VIOLET", "WORLD": "VIOLET", "ENGINE": "YELLOW",
    "INSIGHT": "CYAN", "SKILL": "VIOLET", "THOUGHT": "THOUGHT", "PARTY": "GREEN", "ALLY": "GREEN",
    "EQUIP": "GREEN", "DEFEND": "BLUE", "ESCAPE": "YELLOW", "REWARD": "GREEN", "NAMING": "VIOLET",
}
TAG_COLORS = {}


def set_palette(p):
    """Switch every color role at once: the active theme's palette, or theme.CLASSIC."""
    globals().update(p)
    TAG_COLORS.update({tag: p[role] for tag, role in TAG_ROLES.items()})


set_palette(theme.CLASSIC)
GOOD = re.compile(r"\b(?:NATURAL 20, CRITICAL SUCCESS|CRITICAL HIT|SUCCESS|HIT|DEFEATED)\b")   # roll outcomes, colored
BAD = re.compile(r"\b(?:NATURAL 1, CRITICAL FAILURE|FAILURE|MISS|FALLEN)\b")
ODDS = re.compile(r"\d+% (?:chance|to hit)")
OPTION = re.compile(r"^\s*(\d+|[a-zA-Z]|Enter)\) (.+)$")    # "0) Goblin", "q) quit", "Enter) skip": a menu line
MENU_ROWS = 9
THOUGHT_LINE = re.compile(r"^\((.+?) thinks?: (.+?)\)?\s*$")
PAUSES = {".": 6, "!": 6, "?": 6, "…": 6, "》": 6, ";": 3, ":": 3, ",": 2, "▸": 5}   # typewriter beats, in ticks
HP_ANIM_SECONDS = 1.2
THEME_CHECK_SECONDS = 2.0     # how often the app looks whether the Omarchy theme changed
EVENTS = [   # big moments get a banner: (pattern, make(match) -> (title, subtitle, color role), shown before the story,
             # the art.EVENTS picture above it or None)
    (re.compile(r"^\[TRAVEL\] .+ goes to (.+) \(\d+h"), lambda m: (m.group(1).upper(), "", "BLUE"), True, None),
    (re.compile(r"^\[LEVEL UP\] .+ is now level (\d+)"), lambda m: ("LEVEL UP", f"level {m.group(1)}", "GREEN"), False, "level"),
    (re.compile(r"^\[WORLD VOICE\] Evolution complete\. Race: (.+) -> (.+)\.$"),
     lambda m: ("EVOLUTION", f"{m.group(1)}  ──►  {m.group(2)}", "VIOLET"), False, "evolution"),
    (re.compile(r"^\[WORLD VOICE\] Name acquired: (.+)\.$"), lambda m: ("NAMED", m.group(1), "VIOLET"), False, "named"),
    (re.compile(r"^\[WORLD VOICE\] Rank increased to (.+)\.$"), lambda m: ("RANK UP", m.group(1), "VIOLET"), False, None),
    (re.compile(r"^\[QUEST\] New quest: '(.+?)'"), lambda m: ("NEW QUEST", m.group(1), "CYAN"), False, "quest"),
    (re.compile(r"^\[QUEST COMPLETE\] '(.+?)'"), lambda m: ("QUEST COMPLETE", m.group(1), "CYAN"), False, "done"),
    (re.compile(r"^\[(?:ATTACK|COUNTER|THREAT)\] .+ -> CRITICAL HIT"), lambda m: ("CRITICAL HIT", "", "YELLOW"), False, "critical"),
    (re.compile(r"^\[RESULT\] (.+) is DEFEATED\.$"), lambda m: ("VICTORY", f"{m.group(1)} is defeated", "YELLOW"), False, "victory"),
    (re.compile(r"^\[RESULT\] .+ has FALLEN\.$"), lambda m: ("YOU HAVE FALLEN", "/undo rewinds the last turn", "RED"), False, "fallen"),
    (re.compile(r"^\[PARTY\] (.+) joins you"), lambda m: ("NEW COMPANION", m.group(1), "GREEN"), False, None),
]
SHAKE = re.compile(r"-> CRITICAL HIT|has FALLEN|NATURAL 1, CRITICAL FAILURE")     # the screen shakes for these
FLAVOR = {
    "Loading the model": "Waking the model", "Reading your action": "Interpreting your intent",
    "Building the scene": "Weaving the scene", "Narrating": "Narrating", "Checking the narration": "Checking continuity",
    "Writing a quest": "Drafting a quest", "Fact-checking a card": "Consulting the archives",
    "Writing a lore card": "Consulting the archives", "Working": "Working", "Thinking": "Thinking",
    "Writing a thought": "Reading their mind",
}
SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
TAG = re.compile(r"^\[([A-Z ]+)\]\s*")
DICE = re.compile(r"d20\((\d+)\)")
SYSTEM_PREFIXES = ("[audit]", "[interrupted", "[model error", "[debug", "[researched", "[could not", "[settings]")
SPEECH = re.compile(r"《[^》]*》?|“[^”]*”?|\"[^\"]*\"?")
MAIN_PROMPTS = (">", "> ")
ARG_COMMANDS = {"/card", "/research", "/abandon", "/cards", "/say", "/do"}
MODES = {"do": "What do you do?", "say": "What do you say?"}     # ctrl+t switches; Say speaks what you type


def story_text(line):
    """Story text with dialogue set apart from narration: people's words in one color, the advisor
    skill's 《 》 words in another, an NPC's thought and the advisor's thinking line in their own.
    Styled in full, then sliced while it types, so colors never jump."""
    m = THOUGHT_LINE.match(line)
    if m:
        return Text.assemble((m.group(1), f"bold {THOUGHT}"), (" thinks  ", DIM), (m.group(2), f"italic {THOUGHT}"))
    if line.startswith("⟐"):
        return Text(line, style=blend(CYAN, DIM, 0.35))
    t = Text(line)
    for m in SPEECH.finditer(line):
        t.stylize(ADVISOR if m.group(0).startswith("《") else DIALOGUE, m.start(), m.end())
    return t


def speed_for(line):
    """How fast a line types: the advisor is mechanical, its thinking and people's thoughts are slow."""
    return 0.35 if line.startswith("⟐") else 0.5 if THOUGHT_LINE.match(line) else 1.8 if line.startswith("《") else 1.0


def type_step(text, shown, step):
    """Advance the typewriter by up to `step` characters, stopping after punctuation for a beat.
    Returns (new_shown, ticks_to_hold)."""
    end = min(len(text), shown + step)
    for i in range(shown, end):
        hold = PAUSES.get(text[i])
        if hold and (i + 1 == len(text) or text[i + 1] in " \"”'》"):
            return i + 1, hold
    return end, 0


def event_banners(lines):
    """The banners a turn earns, as (title, subtitle, color role, before_story, art key)."""
    out = []
    for line in lines:
        for rx, make, before, pic in EVENTS:
            m = rx.match(line)
            if m:
                out.append((*make(m), before, pic))
    return out[:3]


def art_text(rows, color, sparkles="", frame=None, fade=0.0):
    """A block of ASCII art in one color (fading toward VIOLET line by line), every row padded to the same width so
    it stays straight when centered. While `frame` counts, `sparkles` twinkle in the blank spots."""
    width = max((len(r) for r in rows), default=0)
    rng = random.Random(frame) if frame is not None and sparkles else None
    t = Text(justify="center")
    for i, row in enumerate(rows):
        row = row.ljust(width)
        if rng:
            row = "".join(rng.choice(sparkles) if ch == " " and rng.random() < 0.04 else ch for ch in row)
        t.append(row + ("\n" if i < len(rows) - 1 else ""), style=f"bold {blend(color, VIOLET, fade * i / max(1, len(rows) - 1))}")
    return t


def themed(make, **kw):
    """A Static that the app can draw again when the theme changes: make() builds its content."""
    w = Static(make(), **kw)
    w.make = make
    return w


def glow(text, color, at, spread=4, to=None, t=None):
    """Text in one color with a bright highlight centered on character `at` (a shimmer, frame by frame)."""
    t = t if t is not None else Text()
    for i, ch in enumerate(text):
        g = max(0.0, 1 - abs(i - at) / spread) if at is not None else 0.0
        t.append(ch, style=f"bold {blend(color, to or BRIGHT, g * 0.85)}")
    return t


def shimmer_at(text, now, speed=14, spread=4):
    """Where the shimmer is on `text` at time `now`: it sweeps across, then waits off the edge."""
    return (now * speed) % (len(text) + 3 * spread) - spread


def gradient(colors, t):
    """A color part way (t from 0 to 1) along a list of colors."""
    t = min(1.0, max(0.0, t)) * (len(colors) - 1)
    i = min(int(t), len(colors) - 2)
    return blend(colors[i], colors[i + 1], t - i)


def menu_option(line):
    """A printed menu line as (key, label, description)."""
    key, text = OPTION.match(line).groups()
    label, _, desc = text.partition(": ")
    return key, label.strip(), desc.strip()


def banner_text(title, subtitle, color, glow_at=None, pic=None, frame=None):
    """A centered banner, with its picture (art.EVENTS) above it; glow_at sweeps a bright highlight across the
    title (the shimmer) and `frame` makes the picture's sparkles twinkle."""
    t = Text(justify="center")
    if pic:
        rows, sparkles = art.lines(art.EVENTS[pic][0]), art.EVENTS[pic][1]
        t.append_text(art_text(rows, color, sparkles, frame, fade=0.5))
        t.append("\n")
    t = glow(f"✦   {title}   ✦", color, glow_at, t=t)
    if subtitle:
        t.append("\n" + subtitle, style=DIM)
    return t


def commands():
    try:
        from .main import COMMANDS
        return COMMANDS
    except Exception:
        return []


class Backend:
    """What ui.py talks to while the app is running. Called from the game thread."""
    def __init__(self, app):
        self.app = app

    def banner(self, art, caption):
        self.app.post(self.app.show_banner, art, caption)

    def status_bar(self, state, meta):
        self.app.post(self.app.show_status, state, meta)

    def engine_block(self, lines):
        self.app.post(self.app.show_engine, list(lines))

    def activity(self, label):
        self.app.post(self.app.set_activity, label)

    def progress(self, label, tokens, cap):
        self.app.post(self.app.set_progress, label, tokens, cap)

    def perf(self, label, seconds, tokens):
        self.app.post(self.app.show_perf, label, seconds, tokens)

    def thought(self, text):
        self.app.post(self.app.show_thought, text)


class TuiWriter:
    """Stands in for sys.stdout inside the game thread."""
    encoding = "utf-8"

    def __init__(self, app):
        self.app, self.buf = app, ""

    def write(self, s):
        if not s:
            return 0
        n = len(s)
        if s == "Narrating...":
            self.app.post(self.app.set_activity, "Narrating")
            return n
        if s.startswith("\x1b[2K\r"):          # the plain terminal's "erase the status line" code
            s = s[len("\x1b[2K\r"):]
        self.buf += s
        while "\n" in self.buf:
            line, self.buf = self.buf.split("\n", 1)
            self.app.post(self.app.add_line, line)
        if self.buf and self.app.in_turn and not self.app.typewriter:
            self.app.post(self.app.show_partial, self.buf)
        return n

    def take_partial(self):
        p, self.buf = self.buf, ""
        return p

    def flush(self):
        pass

    def isatty(self):
        return False


class TuiStdin:
    """Stands in for sys.stdin. Python's input() prints its prompt to stdout, then calls readline()
    here, which waits for the player to press Enter in the input box."""
    encoding = "utf-8"

    def __init__(self, app, writer):
        self.app, self.writer = app, writer

    def readline(self, size=-1):
        prompt = self.writer.take_partial()
        self.app.post(self.app.begin_prompt, prompt)
        line = self.app.answers.get()
        return "" if line is None else line + "\n"

    def isatty(self):
        return False


class SGMApp(App):
    TITLE = "SGM"
    BINDINGS = [
        Binding("ctrl+q", "quit_app", "Quit", priority=True),
        Binding("ctrl+c", "quit_app", "Quit", priority=True),
        Binding("tab", "complete", show=False, priority=True),
        Binding("escape", "escape", show=False, priority=True),
        Binding("pageup", "page_up", show=False),
        Binding("pagedown", "page_down", show=False),
        Binding("f2", "settings", show=False, priority=True),
        Binding("ctrl+t", "toggle_mode", show=False, priority=True),
    ]
    # The $sgm-... colors are the roles in theme.py (get_css_variables below), so they follow the theme.
    CSS = """
    Screen { layout: vertical; }
    #status { height: auto; max-height: 2; padding: 0 1; background: $sgm-panel; }
    #log { height: 1fr; padding: 0 1; scrollbar-size-vertical: 0; scrollbar-size-horizontal: 0; }
    .row { height: auto; width: 100%; }
    .gap { margin-top: 1; }
    .marker { width: 2; height: auto; }
    .dot { color: $sgm-accent; }
    .spark { color: $sgm-violet; }
    .body { width: 1fr; height: auto; }
    .sys { color: $sgm-dim; height: auto; width: 100%; }
    .echo { background: $sgm-bar-bg; height: auto; width: 100%; padding: 0 1; }
    .engine { margin-top: 1; }
    .engine .marker { width: 4; color: $sgm-dim; }
    .rule { height: 1; width: 100%; margin-top: 1; overflow: hidden; }
    .banner { height: auto; width: 100%; }
    .event { height: auto; width: 100%; margin-top: 1; text-align: center; }
    .spacer { height: 0; }
    .boot { height: auto; width: 100%; margin-bottom: 1; border: round $sgm-line; border-title-color: $sgm-accent;
            border-title-style: bold; padding: 0 1; }
    #suggest { display: none; height: auto; max-height: 10; padding: 0 2; background: $sgm-panel; }
    #menu { display: none; height: auto; border: round $sgm-accent; border-title-color: $sgm-accent; border-title-style: bold;
            border-subtitle-color: $sgm-dim; padding: 0 1; margin: 0 1; }
    #activity { height: 1; padding: 0 2; }
    #entry { border: round $sgm-border; background: transparent; padding: 0 1; height: 3; width: 100%;
             border-title-color: $sgm-dim; }
    #entry:focus { border: round $sgm-accent; }
    #entry.say { border-title-color: $sgm-accent; border-title-style: bold; }
    #settings { display: none; height: auto; border: round $sgm-accent; padding: 0 1; margin: 0 1; }
    #settings .srow { height: auto; width: 100%; }
    #settings .slabel { width: 18; padding: 1 0 0 0; color: $sgm-dim; }
    #settings Select, #settings Input { width: 1fr; }
    #settings Button { margin: 0 1 0 0; }
    #set_note { color: $sgm-dim; }
    #footer { height: 1; padding: 0 2; }
    #keys { width: 1fr; color: $sgm-hint; }
    #meta { width: auto; color: $sgm-hint; }
    """

    def __init__(self, runner=None):
        self._theme_sig = theme.signature()
        self.following = theme.load()      # the Omarchy theme's palette, or None: SGM's own colors
        set_palette(self.following or theme.CLASSIC)
        super().__init__()
        self.runner = runner
        self.answers = queue.Queue()
        self.transcript = []             # every line shown, kept for tests and for copying
        self.in_turn = False
        self.waiting = False
        self.busy = True
        self.activity_label = "Loading the model"
        self.prompt_text = ""
        self.busy_since = time.time()
        self.history, self.hist_i = [], 0
        self.status_text = ""
        self.activity_text = ""
        self.exit_when_done = True
        self.typewriter = config.TYPEWRITER and config.AUDIT != "off"
        self.prog = {"label": "", "tokens": 0, "cap": 0, "t0": time.time()}
        self.last_perf = ""
        self.sugg, self.sel, self.sel_explicit = [], 0, False
        self.ctx = {"items": [], "npcs": [], "exits": [], "inventory": [], "hub": False, "cards": [],
                    "wares": [], "sellable": [], "evolve": [], "party": []}
        self._cards_world = None
        self._queue = collections.deque()  # widgets waiting to be shown, in order
        self._typing = None                # the line currently typing itself out
        self._skip = False
        self._turn_buf = []                # story lines held until the dice have been shown
        self._live = None
        self._live_body = None
        self._msg_started = False
        self._new_para = True
        self._status = None                # (state, meta) of the last status bar, redrawn while the HP bar moves
        self._art_place = None             # the place whose picture was shown last
        self._hp_shown, self._hp_anim = None, None
        self._opts = []                    # menu lines printed since the last prompt ("0) Goblin")
        self._last_sys = ""                # the last plain line shown: a menu's title
        self.menu = None                   # {"title", "opts": [(key, label, desc)], "sel"} while a menu is open
        self.mode = "do"                   # "say": what you type at the story prompt is spoken (ctrl+t)

    # ------------------------------------------------------------ layout
    def compose(self) -> ComposeResult:
        yield Static("", id="status")
        yield VerticalScroll(id="log")
        with Vertical(id="settings"):
            yield themed(lambda: Text.assemble(("Model settings", "bold"), ("   enter applies · tab next field · esc closes", DIM)))
            for label, widget in (("Narrator model", Select([(config.MODEL, config.MODEL)], allow_blank=False, id="set_model")),
                                  ("Director model", Select([("same as narrator", "same")], allow_blank=False, id="set_director")),
                                  ("Context (tokens)", Input(id="set_ctx")), ("Temperature", Input(id="set_temp"))):
                with Horizontal(classes="srow"):
                    yield Static(label, classes="slabel")
                    yield widget
            yield Static("", id="set_note")
            with Horizontal(classes="srow"):
                yield Button("Apply", id="set_apply", variant="primary")
                yield Button("Apply and save as default", id="set_save")
                yield Button("Close", id="set_close")
        yield Static("", id="suggest")
        yield Static("", id="menu")
        yield Static("", id="activity")
        yield Input(id="entry")
        with Horizontal(id="footer"):
            yield Static("", id="keys")
            yield Static("", id="meta")

    def on_mount(self):
        self._use_terminal_colors()
        self._draw_header()
        self._show_mode()
        self.query_one("#log").anchor()
        self.query_one("#entry").focus()
        self.set_interval(0.1, self._tick)
        self.set_interval(1 / 30, self._type_tick)
        self.set_interval(THEME_CHECK_SECONDS, self._theme_tick)
        self._update_footer()
        threading.Thread(target=self._run_game, daemon=True).start()

    # ------------------------------------------------------------ colors that follow the theme
    def _use_terminal_colors(self):
        """Let the terminal's own background and text color through (they follow the Omarchy theme by
        themselves), instead of Textual painting its own. The theme is called ansi-dark / ansi-light in
        Textual 8 and textual-ansi before that."""
        for name in ("ansi-light" if theme.contrast(PANEL, "#000000") > theme.contrast(PANEL, "#ffffff") else "ansi-dark",
                     "textual-ansi"):
            try:
                self.theme = name
                return
            except Exception:
                continue

    def get_css_variables(self):
        """Textual's own variables, plus SGM's color roles as $sgm-accent, $sgm-dim and so on."""
        v = super().get_css_variables()
        v.update({"sgm-" + role.lower().replace("_", "-"): globals()[role] for role in theme.CLASSIC if role != "ADVISOR"})
        return v

    def _theme_tick(self):
        """Has the Omarchy theme changed? Then take its colors, now."""
        sig = theme.signature()
        if sig is None or sig == self._theme_sig:
            return                          # no file (or Omarchy is in the middle of swapping it): keep what we have
        pal = theme.load()
        if pal is None and config.THEME != "classic":
            return                          # not readable yet: look again on the next tick
        self._theme_sig = sig
        self.apply_palette(pal)

    def apply_palette(self, pal):
        """Use these colors (None: SGM's own) for the styles, for everything already on screen, and for
        whatever is drawn next."""
        self.following = pal
        set_palette(pal or theme.CLASSIC)
        self._use_terminal_colors()             # a light theme after a dark one, or the other way around
        self.refresh_css(animate=False)
        typing = self._typing["body"] if self._typing else None
        for w in self.query(Static):
            make = getattr(w, "make", None)
            if make and w is not typing:
                w.update(make())
        if typing is not None:
            self._typing["styled"] = typing.make()      # the rest of the line types in the new colors
        if self._status:
            self._draw_status()
        else:
            self._draw_header()
        self._render_menu()
        self._render_suggestions()

    def colors_label(self):
        """Where the colors come from, for the welcome box."""
        return f"{theme.name()} (follows your Omarchy theme)" if self.following else "classic (SGM's own colors)"

    def _draw_header(self):
        """The top line before a game is loaded."""
        self.query_one("#status", Static).update(
            Text.assemble((" SGM", f"bold {ACCENT}"), ("  Saga GameMaster", DIM), (f"  v{config.VERSION}", FAINT)))

    # ------------------------------------------------------------ the game thread
    def post(self, fn, *args):
        """Run fn(*args) on the app thread. Safe to call from the game thread; quiet if the app is closing."""
        try:
            self.call_from_thread(fn, *args)
        except Exception:
            pass

    def _run_game(self):
        writer = TuiWriter(self)
        ok = True
        ui.set_backend(Backend(self))
        old_in = sys.stdin
        try:
            with contextlib.redirect_stdout(writer), contextlib.redirect_stderr(writer):
                sys.stdin = TuiStdin(self, writer)
                (self.runner or _default_runner)()
        except SystemExit as e:
            ok = not e.code
        except BaseException:
            ok = False
            self.post(self.add_line, traceback.format_exc())
        finally:
            sys.stdin = old_in
            ui.set_backend(None)
        if ok and self.exit_when_done:
            self.post(self.exit)
        else:
            self.post(self.game_stopped)

    # ------------------------------------------------------------ the display queue
    def _log(self):
        return self.query_one("#log", VerticalScroll)

    def _enqueue(self, widget, type_body=None, type_text=None, after=None, style=story_text, speed=None):
        """Show widgets strictly in order. A widget with type_text types itself out before the next one
        appears; style(text) colors it."""
        self._queue.append((widget, type_body, type_text, after, style, speed))
        self._pump()

    def _pump(self):
        while self._queue and self._typing is None:
            widget, body, text, after, style, speed = self._queue.popleft()
            self._drop_live()
            self._log().mount(widget)
            try:
                widget.styles.opacity = 0.0
                widget.styles.animate("opacity", value=1.0, duration=0.25)
            except Exception:
                pass
            if after:
                after()
            if text is not None:
                body.make = lambda style=style, text=text: style(text)     # drawn again when the theme changes
                if self.typewriter and not self._skip:
                    self._typing = {"body": body, "text": text, "styled": body.make(), "shown": 0, "hold": 0,
                                    "speed": speed or speed_for(text)}
                else:
                    body.update(body.make())
        if not self._queue and self._typing is None:
            self._skip = False

    def _type_tick(self):
        t = self._typing
        if t is None:
            return
        if t["hold"]:                      # a beat after a sentence, a comma, a thinking step
            t["hold"] -= 1
            return
        if t["shown"] >= len(t["text"]):
            self._typing = None
            self._pump()
            return
        step = max(1, round(config.TYPE_SPEED / 30 * t["speed"]))
        t["shown"], t["hold"] = type_step(t["text"], t["shown"], step)
        t["body"].update(t["styled"][:t["shown"]])

    def finish_animations(self):
        """Show everything that is still typing or waiting, right now."""
        if self._typing:
            self._typing["body"].update(self._typing["styled"])
            self._typing = None
        self._skip = True
        self._pump()

    def _drop_live(self):
        if self._live is not None:
            self._live.remove()
            self._live = None

    # ------------------------------------------------------------ drawing (app thread only)
    def show_banner(self, art, caption):
        lines = art.split("\n")

        def logo():
            t = Text()
            for i, line in enumerate(lines):
                t.append(line + ("\n" if i < len(lines) - 1 else ""),
                         style=f"bold {blend(ACCENT, VIOLET, i / max(1, len(lines) - 1))}")
            return t
        self._enqueue(themed(logo, classes="banner"))
        rows = [("model", config.MODEL), ("context", f"{config.NUM_CTX:,} tokens"), ("audit", config.AUDIT)]
        try:
            for wid in world.list_worlds():
                meta, cards = world.load_world(wid)
                rows.append(("world", f"{meta['title']}  ({len(cards)} story cards)"))
        except Exception:
            pass

        def boot():
            t = Text()
            t.append(caption + f"   v{config.VERSION}\n\n", style=DIM)
            for k, v in rows + [("colors", self.colors_label())]:
                t.append("  ◆ ", style=ACCENT)
                t.append(f"{k:<9}", style=DIM)
                t.append(f"{v}\n", style=TEXT)
            return t
        box = themed(boot, classes="boot")
        box.border_title = "✻ Welcome"
        self._enqueue(box)

    def show_status(self, state, meta):
        p = state["player"]
        frac = max(0.0, p["hp"] / p["max_hp"]) if p["max_hp"] else 0
        if self._hp_shown is not None and abs(frac - self._hp_shown) > 1e-9 and self.typewriter:
            self._hp_anim = {"from": self._hp_shown, "to": frac, "t0": time.time(),
                             "flash": RED if frac < self._hp_shown else GREEN}
        self._hp_shown, self._status = frac, (state, meta)
        self._draw_status()
        self._refresh_context(state, meta)
        where = f"{ui.fmt_clock(state['clock'])} · {state['location']} "

        def rule():
            t = Text("── ", style=FAINT, no_wrap=True, overflow="crop")
            t.append(where, style=DIM)
            t.append("─" * 300, style=FAINT)
            return t
        self._enqueue(themed(rule, classes="rule"))
        self.in_turn, self._msg_started, self._new_para = True, False, True

    def _draw_status(self):
        """The status bar. While HP changes, the bar drains or fills and the number flashes."""
        state, meta = self._status
        p, a = state["player"], self._hp_anim
        k = min(1.0, (time.time() - a["t0"]) / HP_ANIM_SECONDS) if a else 1.0
        frac = a["from"] + (a["to"] - a["from"]) * k if a else self._hp_shown
        if a and k >= 1.0:
            self._hp_anim = None
        hp_color = GREEN if frac > 0.5 else YELLOW if frac > 0.25 else RED
        num_color = blend(a["flash"], hp_color, k) if a else hp_color
        filled = round(frac * 10)
        t = Text(" ")
        sep = lambda: t.append("  │  ", style=LINE)
        t.append(p["name"], style="bold")
        t.append(f"  {p['race']} Lv {p['level']}", style=DIM)
        sep()
        t.append("HP ", style=DIM)
        for i in range(filled):
            t.append("━", style=gradient([RED, YELLOW, GREEN], i / 9))
        t.append("━" * (10 - filled), style=TRACK)
        t.append(f" {p['hp']}/{p['max_hp']}", style=f"bold {num_color}" if a else hp_color)
        sep()
        t.append(ui.power_text(meta, p), style=VIOLET)
        sep()
        t.append(f"{p.get('coins', 0)} coins", style=YELLOW)
        sep()
        t.append(state["location"], style=BLUE)
        sep()
        t.append(ui.fmt_clock(state["clock"]), style=DIM)
        active = [q for q in state.get("quests", []) if q.get("status") == "active"]
        if active:
            sep()
            t.append(f"{len(active)} quest{'s' if len(active) > 1 else ''}", style=CYAN)
        party = state.get("party") or []
        if party:
            sep()
            t.append(f"{len(party)} all{'ies' if len(party) > 1 else 'y'}", style=GREEN)
        self.status_text = t.plain
        self.query_one("#status", Static).update(t)

    def _engine_text(self, lines, scramble=False):
        body = Text()
        for i, line in enumerate(lines):
            if i:
                body.append("\n")
            m = TAG.match(line)
            rest = line[m.end():] if m else line
            if scramble:
                d = DICE.search(rest)
                if d:
                    rest = rest[:d.start()] + f"d20({random.randint(1, 20)})  rolling..."
            if m:
                body.append(f"[{m.group(1)}] ", style=TAG_COLORS.get(m.group(1), DIM))
            style = f"bold {VIOLET}" if m and m.group(1) in ("WORLD VOICE", "LEVEL UP") else DIM
            body.append(rest, style=style)
        if not scramble:
            body.highlight_regex(GOOD, f"bold {GREEN}")
            body.highlight_regex(BAD, f"bold {RED}")
        body.highlight_regex(ODDS, YELLOW)
        return body

    def show_engine(self, lines):
        was_turn = self.in_turn
        self.in_turn = False
        if lines:
            self.transcript.append("\n".join(lines))
            body = themed(lambda: self._engine_text(lines), classes="body")
            row = Horizontal(Static("  ⎿", classes="marker"), body, classes="row engine")
            has_dice = any(DICE.search(l) for l in lines)
            after = (lambda: self._roll_dice(body, lines)) if has_dice and self.typewriter else None
            if after:
                body.update(self._engine_text(lines, scramble=True))     # the dice are still rolling
            self._enqueue(row, after=after)
        banners = event_banners(lines)
        state = self._status[0] if self._status else None
        if state and state.get("scene") and state["location"] != self._art_place:
            self._art_place = state["location"]          # somewhere new (or the first look): its picture first
            kind, role, rows = art.place_art(state["location"], state["scene"])
            self._enqueue(themed(lambda: art_text(rows, globals()[role], fade=0.35), classes="event place-art"))
            if not any(b[3] for b in banners):
                banners.insert(0, (state["location"].upper(), "", "BLUE", True, None))
        for b in banners:
            if b[3]:
                self._banner(b[0], b[1], b[2], b[4])     # a new place: its name before the story describes it
        if was_turn or self._turn_buf:
            self._flush_story()
        for b in banners:
            if not b[3]:
                self._banner(b[0], b[1], b[2], b[4])
        if self.typewriter and any(SHAKE.search(l) for l in lines):
            self._enqueue(Static("", classes="spacer"), after=self._shake)

    def _shake(self):
        """The story jolts sideways for a moment: a critical hit, a critical failure, a fall."""
        log, steps = self._log(), iter([2, -2, 1, -1, 1, 0])
        self.set_interval(0.05, lambda: setattr(log.styles, "offset", (next(steps, 0), 0)), repeat=6)

    def _banner(self, title, subtitle, role, pic=None):
        color = lambda: globals()[role]          # the role's color now, so an old banner follows a new theme
        widget = themed(lambda: banner_text(title, subtitle, color(), pic=pic), classes="event")
        width = len(title) + 8
        frames = width + 8 + (30 if pic and art.EVENTS[pic][1] else 0)    # sparkles twinkle a little longer

        def shimmer():
            frame = {"n": 0}

            def step():
                frame["n"] += 1
                done = frame["n"] >= frames
                at = frame["n"] - 4 if frame["n"] < width + 8 else None
                widget.update(banner_text(title, subtitle, color(), at, pic, None if done else frame["n"]))
            self.set_interval(0.04, step, repeat=frames)
        self._enqueue(widget, after=shimmer if self.typewriter else None)

    def show_thought(self, text):
        """How the game read what you typed: its thought process, shown before anything is decided."""
        body = Static(Text(""), classes="body")
        self._enqueue(Horizontal(Static("✧", classes="marker spark"), body, classes="row"),
                      type_body=body, type_text=text, style=lambda s: Text(s, style=f"italic {blend(VIOLET, DIM, 0.45)}"),
                      speed=1.6)

    def _roll_dice(self, body, lines):
        frames = {"n": 0}

        def frame():
            frames["n"] += 1
            body.update(self._engine_text(lines, scramble=frames["n"] < 9))
        self.set_interval(0.07, frame, repeat=9)

    def _flush_story(self):
        buf, self._turn_buf = self._turn_buf, []
        for line in buf:
            self._render_line(line, story=not line.startswith(SYSTEM_PREFIXES))

    def add_line(self, line):
        self.transcript.append(line)
        if not self.in_turn and OPTION.match(line):
            self._opts.append(line)          # part of a menu: shown as one when the prompt comes
            return
        self._flush_opts()
        if self.in_turn and self.typewriter:
            self._turn_buf.append(line)      # hold the story until the dice have been shown
            return
        self._render_line(line, story=self.in_turn and not line.startswith(SYSTEM_PREFIXES))

    def _render_line(self, line, story):
        if story:
            if not line.strip():
                self._new_para = True
                return
            first = not self._msg_started
            classes = "row" + (" gap" if (self._new_para and not first) or first else "")
            self._msg_started, self._new_para = True, False
            body = Static(Text(""), classes="body")
            self._enqueue(Horizontal(Static("●" if first else " ", classes="marker dot"), body, classes=classes),
                          type_body=body, type_text=line)
        else:
            if line.strip():
                self._last_sys = line.strip()
            self._enqueue(Static(Text(line if line.strip() else " "), classes="sys"))

    def _flush_opts(self):
        opts, self._opts = self._opts, []
        for o in opts:
            self._render_line(o, story=False)

    def show_partial(self, text):
        """The unfinished last line while a reply is streaming in (only when the typewriter is off)."""
        if self._queue or self._typing:
            return
        if self._live is None:
            self._live_body = Static(story_text(text), classes="body")
            self._live = Horizontal(Static(" " if self._msg_started else "●", classes="marker dot"), self._live_body,
                                    classes="row")
            self._log().mount(self._live)
        else:
            self._live_body.update(story_text(text))

    def set_activity(self, label):
        if label:
            self.activity_label = label

    def set_progress(self, label, tokens, cap):
        if label != self.prog["label"] or tokens < self.prog["tokens"]:
            self.prog = {"label": label, "tokens": tokens, "cap": cap, "t0": time.time()}
        else:
            self.prog["tokens"] = tokens
        self.activity_label = label

    def show_perf(self, label, seconds, tokens):
        speed = f" · {tokens / seconds:.0f} tok/s" if seconds > 0.5 and tokens else ""
        self.last_perf = f"last {label.lower()} {seconds:.0f}s{speed}"
        self._update_footer()

    def begin_prompt(self, prompt):
        self._drop_live()
        if self._turn_buf:                    # a turn that ended without an engine panel
            self._flush_story()
        self.in_turn = False
        self.prompt_text = prompt.strip()
        if self._opts and self.prompt_text not in MAIN_PROMPTS:
            self.menu = {"title": self._last_sys, "opts": [menu_option(o) for o in self._opts], "sel": 0}
            self._opts = []
        else:
            self._flush_opts()
            self.menu = None
        self._render_menu()
        self.waiting, self.busy = True, False
        self.activity_label = "Working"
        self.prog = {"label": "", "tokens": 0, "cap": 0, "t0": time.time()}
        self.query_one("#entry", Input).focus()
        self._update_suggestions(self.query_one("#entry", Input).value)

    def game_stopped(self):
        self.busy, self.waiting = False, False
        self.prompt_text = ""
        if self._turn_buf:
            self._flush_story()
        self.in_turn = False
        self.add_line("The game has stopped. Press ctrl+q to close this window.")

    # ------------------------------------------------------------ autocomplete
    def _refresh_context(self, state, meta):
        sc = state.get("scene") or {}
        self.ctx["items"] = [i["name"] for i in sc.get("items", []) if not i.get("hidden")]
        self.ctx["npcs"] = [n["name"] for n in sc.get("npcs", [])]
        self.ctx["exits"] = [e["label"] for e in sc.get("exits", [])]
        self.ctx["inventory"] = [i["name"] if isinstance(i, dict) else str(i) for i in state["player"].get("inventory", [])]
        self.ctx["evolve"] = list(state.get("evolution_offer") or [])
        self.ctx["party"] = [c["name"] for c in state.get("party") or []]
        self.ctx["hostile"] = any(n.get("hostile") for n in sc.get("npcs", []))
        self.ctx["gear"] = [i for i in self.ctx["inventory"] if set(world.item_stats(meta, i)) & set(world.SLOTS.values())]
        self.ctx["equipped"] = [n for n in (state["player"].get("equipped") or {}).values() if n in self.ctx["inventory"]]
        try:
            from . import scene as scene_mod, tracker
            self.ctx["hub"] = bool(sc) and scene_mod.can_offer_quest(meta, state)
            shop = scene_mod.shop_here(sc) if sc else None
            self.ctx["wares"] = [w["name"] for w in shop["wares"]] if shop else []
            self.ctx["sellable"] = [i for i in self.ctx["inventory"]
                                    if any(tracker.tokens(i) == tracker.tokens(w) for w in self.ctx["wares"])]
        except Exception:
            self.ctx.update(hub=False, wares=[], sellable=[])
        wid = meta.get("id")
        if wid and wid != self._cards_world:
            try:
                self.ctx["cards"] = sorted({c["name"] for c in world.load_world(wid)[1]})
                self._cards_world = wid
            except Exception:
                pass

    def suggestions_for(self, value):
        """What to offer for what has been typed so far. Commands after '/', otherwise the actions
        that make sense right now (things you can see, people present, exits, items you carry)."""
        v = value.lower()
        if value.startswith("/"):
            if " " in value:
                cmd, arg = value.split(" ", 1)
                if cmd in ("/card", "/research", "/cards"):
                    a = arg.lower().strip()
                    hits = [n for n in self.ctx["cards"] if a and a in n.lower()]
                    hits.sort(key=lambda n: (not n.lower().startswith(a), len(n)))
                    return [(f"{cmd} {n}", "story card") for n in hits[:8]]
                return []
            return [((c + (" " if a else "")), d) for c, a, d in commands() if c.startswith(v)][:10]
        if not v.strip():
            return []
        options = [("look around", "see what is here"), ("search the area", "roll to find hidden things"),
                   ("rest", "recover HP, lets time pass")]
        if self.ctx["hub"]:
            options.append(("ask for work", "get a quest here"))
        options += [(f"take the {i}", "item here") for i in self.ctx["items"]]
        options += [(f"talk to {n}", "present") for n in self.ctx["npcs"]]
        options += [(f"help {n}", "present") for n in self.ctx["npcs"]]
        options += [(f"recruit {n}", "ask them to join you") for n in self.ctx["npcs"] if n not in self.ctx["party"]]
        options += [(f"dismiss {n}", "your companion") for n in self.ctx["party"]]
        options += [(f"attack {n}", "present") for n in self.ctx["npcs"]]
        if self.ctx.get("hostile"):
            options.append(("defend", "raise your guard: harder to hit this turn"))
        options += [(f"equip the {i}", "weapon or armor") for i in self.ctx.get("gear", []) if i not in self.ctx.get("equipped", [])]
        options += [(f"unequip the {i}", "put it away") for i in self.ctx.get("equipped", [])]
        options += [(f"go {e}", "exit") for e in self.ctx["exits"]]
        options += [(f"use the {i}", "you carry it") for i in self.ctx["inventory"]]
        options += [(f"buy the {w}", "for sale here") for w in self.ctx["wares"]]
        options += [(f"sell the {i}", "the trader buys it") for i in self.ctx["sellable"]]
        options += [(f"evolve into {e}", "the World Voice offers it") for e in self.ctx["evolve"]]
        words = v.split()
        starts = lambda w, opt: any(ow.startswith(w) for ow in opt.lower().split())
        hits = [o for o in options if o[0].startswith(v) or all(starts(w, o[0]) for w in words)]
        hits.sort(key=lambda o: not o[0].startswith(v))
        return [] if len(hits) == 1 and hits[0][0] == v else hits[:8]

    def _update_suggestions(self, value):
        if not self.waiting or self.prompt_text not in MAIN_PROMPTS or (self.mode == "say" and not value.startswith("/")):
            self.sugg = []                   # in Say mode you are speaking: only commands are offered
        else:
            self.sugg = self.suggestions_for(value)
        self.sel, self.sel_explicit = 0, False
        self._render_suggestions()

    def _render_suggestions(self):
        box = self.query_one("#suggest", Static)
        if not self.sugg:
            box.styles.display = "none"
            self._update_footer()
            return
        t = Text()
        width = max(len(s) for s, _ in self.sugg) + 3
        for i, (s, d) in enumerate(self.sugg):
            if i:
                t.append("\n")
            chosen = i == self.sel
            t.append("❯ " if chosen else "  ", style=ACCENT)
            t.append(f"{s.strip():<{width}}", style=f"bold {HILITE}" if chosen else TEXT)
            t.append(d, style=DIM)
        box.update(t)
        box.styles.display = "block"
        self._update_footer()

    def _render_menu(self):
        """A numbered choice as a menu: arrow keys move, Enter picks. Typing the number still works."""
        box = self.query_one("#menu", Static)
        if not self.menu:
            box.styles.display = "none"
            return
        opts, sel = self.menu["opts"], self.menu["sel"]
        top = min(max(0, sel - MENU_ROWS // 2), max(0, len(opts) - MENU_ROWS))
        t = Text()
        if top:
            t.append(f"  ↑ {top} more\n", style=FAINT)
        avail = max(20, self.size.width - 6)                       # margin, border and padding
        width = min(avail - 7, max(len(label) for _, label, _ in opts[top:top + MENU_ROWS]) + 2)
        room = avail - 7 - width                                    # one line per option: cut, never wrap
        for i in range(top, min(len(opts), top + MENU_ROWS)):
            key, label, desc = opts[i]
            label = label if len(label) < width else label[:width - 2] + "…"
            desc = "" if room < 12 else desc if len(desc) <= room else desc[:room - 1] + "…"
            chosen = i == sel
            t.append("❯ " if chosen else "  ", style=f"bold {ACCENT}")
            t.append(f"{'' if key == 'Enter' else key + '.':>4} ", style=ACCENT if chosen else FAINT)
            t.append(f"{label:<{width}}", style=f"bold {HILITE}" if chosen else TEXT)
            t.append(desc, style=blend(HILITE, DIM, 0.5) if chosen else DIM)
            t.append("\n")
        rest = len(opts) - top - MENU_ROWS
        if rest > 0:
            t.append(f"  ↓ {rest} more\n", style=FAINT)
        t.rstrip()
        box.update(t)
        box.border_title = self.menu["title"][:80] or "Choose"
        box.border_subtitle = "↑↓ choose · enter select · or type"
        box.styles.display = "block"

    def on_input_changed(self, event: Input.Changed):
        if event.input.id == "entry":
            self._update_suggestions(event.value)

    def action_complete(self):
        if self._settings_open():
            self.screen.focus_next()
            return
        self._complete()

    def _complete(self):
        if not self.sugg:
            return
        entry = self.query_one("#entry", Input)
        entry.value = self.sugg[self.sel][0]
        entry.cursor_position = len(entry.value)
        self._update_suggestions(entry.value)

    # ------------------------------------------------------------ input
    def on_input_submitted(self, event: Input.Submitted):
        if event.input.id != "entry":
            self._apply_settings(save=False)         # enter in a settings field
            return
        text = event.value
        if self.sugg and self.sel_explicit:
            choice = self.sugg[self.sel][0]
            if choice.strip() in ARG_COMMANDS and choice.endswith(" "):
                event.input.value = choice                  # a command that needs a name: let them type it
                event.input.cursor_position = len(choice)
                self._update_suggestions(choice)
                return
            text = choice.strip()
        if text.strip().lower() == "/settings":             # the panel, even while the game is busy
            event.input.value = ""
            self.sugg = []
            self._render_suggestions()
            self.action_settings()
            return
        if not self.waiting:
            return                       # the game is busy; keep what was typed
        menu, shown = self.menu, None
        if menu:
            if not text.strip():                          # Enter on the highlighted choice
                key = menu["opts"][menu["sel"]][0]
                text = "" if key == "Enter" else key
            shown = next((label for key, label, _ in menu["opts"] if key.lower() == text.strip().lower()
                          or (key == "Enter" and not text.strip())), None)
            self.menu = None
            self._render_menu()
        self.finish_animations()
        event.input.value = ""
        self.sugg = []
        self._render_suggestions()
        self.waiting, self.busy, self.busy_since = False, True, time.time()
        if text.strip():
            self.history.append(text)
        self.hist_i = len(self.history)
        if self.mode == "say" and self.prompt_text in MAIN_PROMPTS and not menu and not text.strip().startswith("/"):
            from .engine import speech
            text = speech(text)                       # Say mode: what you typed is said aloud, word for word
        self.transcript.append("> " + text)
        if self.prompt_text and self.prompt_text not in MAIN_PROMPTS and not menu:   # a menu's title is already shown
            self._enqueue(Static(Text(self.prompt_text), classes="sys gap"))
        said = shown or text
        echo = themed(lambda: Text.assemble(("❯ ", ACCENT), said),
                      classes="echo" + ("" if self.prompt_text not in MAIN_PROMPTS else " gap"))
        self._enqueue(echo)
        self._log().anchor()
        self.answers.put(text)

    def on_key(self, event):
        if event.key not in ("up", "down") or self._settings_open():
            return
        if self.menu:
            self.menu["sel"] = (self.menu["sel"] + (1 if event.key == "down" else -1)) % len(self.menu["opts"])
            self._render_menu()
        elif self.sugg:
            self.sel = (self.sel + (1 if event.key == "down" else -1)) % len(self.sugg)
            self.sel_explicit = True
            self._render_suggestions()
        elif self.history:
            self.hist_i = max(0, min(len(self.history), self.hist_i + (-1 if event.key == "up" else 1)))
            entry = self.query_one("#entry", Input)
            entry.value = self.history[self.hist_i] if self.hist_i < len(self.history) else ""
            entry.cursor_position = len(entry.value)
        event.stop()

    # ------------------------------------------------------------ the activity line and footer
    def _tick(self):
        try:
            act = self.query_one("#activity", Static)
        except Exception:
            return                       # the window is closing
        if self.busy:
            frame = SPINNER[int(time.time() * 10) % len(SPINNER)]
            secs = int(time.time() - self.busy_since)
            label = FLAVOR.get(self.activity_label, self.activity_label) + "…"
            t = Text.assemble((frame + " ", ACCENT))
            glow(label, ACCENT, shimmer_at(label, time.time()), to=blend(ACCENT, BRIGHT, 0.75), t=t)
            t.append(f" {secs}s", style=DIM)
            p = self.prog
            if p["label"] and p["cap"]:
                if p["tokens"] == 0:
                    t.append("   · reading the story so far", style=DIM)
                else:
                    filled = min(12, round(12 * p["tokens"] / p["cap"]))
                    elapsed = max(0.1, time.time() - p["t0"])
                    t.append("   ")
                    for i in range(filled):
                        t.append("━", style=gradient([ACCENT, VIOLET], i / 11))
                    t.append("━" * (12 - filled), style=TRACK)
                    t.append(f"  {p['tokens']} tokens · {p['tokens'] / elapsed:.0f} tok/s", style=DIM)
            self.activity_text = t.plain
            act.update(t)
        elif self.waiting and self.prompt_text:
            label = MODES[self.mode] if self.prompt_text in MAIN_PROMPTS else self.prompt_text
            act.update(Text(label, style=DIM))
        else:
            act.update("")
        if self._hp_anim and self._status:          # the HP bar is still moving
            self._draw_status()
        self._update_footer()

    def _scrolled_up(self):
        log = self._log()
        return log.max_scroll_y > 0 and log.scroll_y < log.max_scroll_y - 1

    def _update_footer(self):
        try:
            keys = self.query_one("#keys", Static)
            meta = self.query_one("#meta", Static)
        except Exception:
            return
        if self.menu:
            k = "↑↓ choose · enter select · or type the number"
        elif self.sugg:
            k = "tab complete · ↑↓ choose · enter run · esc close"
        elif self._typing or self._queue:
            k = "esc show it all now"
        elif self._scrolled_up():
            k = "▼ esc jump to the latest · pgup/pgdn scroll"
        else:
            k = (f"ctrl+t {'do' if self.mode == 'say' else 'say'} · / commands · tab complete · ↑↓ history · "
                 "pgup/pgdn scroll · ctrl+q quit")
        keys.update(Text(k))
        model = config.MODEL.split("/")[-1]
        meta.update(Text(f"{model} · {config.NUM_CTX // 1024}k ctx" + (f" · {self.last_perf}" if self.last_perf else "")))

    # ------------------------------------------------------------ actions
    def action_escape(self):
        if self._settings_open():
            self._close_settings()
        elif self.sugg:
            self.sugg = []
            self._render_suggestions()
        elif self._typing or self._queue:
            self.finish_animations()
        else:
            self._log().scroll_end(animate=False)
            self._log().anchor()

    def action_toggle_mode(self):
        """Do or Say, like AI Dungeon. In Say mode what you type at the story prompt is spoken, word for word."""
        if self._settings_open():
            return
        self.mode = "say" if self.mode == "do" else "do"
        self._show_mode()
        self._update_suggestions(self.query_one("#entry", Input).value)

    def _show_mode(self):
        entry = self.query_one("#entry", Input)
        entry.border_title = self.mode
        entry.set_class(self.mode == "say", "say")
        self._update_footer()

    def action_quit_app(self):
        self.answers.put(None)
        self.exit()

    def action_page_up(self):
        self._log().scroll_page_up(animate=False)

    def action_page_down(self):
        log = self._log()
        log.scroll_page_down(animate=False)

    # ------------------------------------------------------------ the settings panel (F2, /settings)
    def _settings_open(self):
        return self.query_one("#settings").display

    def action_settings(self):
        if self._settings_open():
            self._close_settings()
            return
        from . import llm
        try:
            installed = llm.list_models()
        except Exception:
            installed = []
        models = list(dict.fromkeys(installed + [config.MODEL, config.DIRECTOR_MODEL]))
        self.query_one("#set_model", Select).set_options([(m, m) for m in models])
        self.query_one("#set_model", Select).value = config.MODEL
        self.query_one("#set_director", Select).set_options([("same as narrator", "same")] + [(m, m) for m in models])
        self.query_one("#set_director", Select).value = "same" if config.DIRECTOR_MODEL == config.MODEL else config.DIRECTOR_MODEL
        self.query_one("#set_ctx", Input).value = str(config.NUM_CTX)
        self.query_one("#set_temp", Input).value = str(config.NARRATOR_OPTIONS["temperature"])
        self.query_one("#set_note", Static).update(Text(
            "Changes apply from the next model call. On an 8 GB GPU, more than 8,192 tokens of context needs "
            "scripts/ollama-tune.sh." + ("" if installed else "  (Ollama did not answer: only the current models are listed.)")))
        self.query_one("#settings").display = True
        self.query_one("#set_model", Select).focus()

    def _close_settings(self):
        self.query_one("#settings").display = False
        self.query_one("#entry", Input).focus()

    def on_button_pressed(self, event: Button.Pressed):
        if event.button.id == "set_close":
            self._close_settings()
        elif event.button.id in ("set_apply", "set_save"):
            self._apply_settings(save=event.button.id == "set_save")

    def _apply_settings(self, save):
        """Read the panel, then change the settings in the background (loading a model takes a while)."""
        from . import main
        director = self.query_one("#set_director", Select).value
        model = self.query_one("#set_model", Select).value
        changes = {"model": model, "director": model if director == "same" else director,
                   "num_ctx": self.query_one("#set_ctx", Input).value.strip(),
                   "temperature": self.query_one("#set_temp", Input).value.strip()}
        say = lambda s: self.post(self._render_line, "[settings] " + s, False)
        self._close_settings()

        def work():
            try:
                err = main.apply_settings(say, **changes)
            except ValueError as e:                   # not a number
                err = str(e)
            if err:
                say(f"Not changed: {err}.")
                return
            say(f"Now using {config.MODEL} (director {config.DIRECTOR_MODEL}), {config.NUM_CTX:,} tokens of context, "
                f"temperature {config.NARRATOR_OPTIONS['temperature']}.")
            if save:
                say(f"Saved as your default in {config.save_settings()}.")
            self.post(self._update_footer)
        threading.Thread(target=work, daemon=True).start()


def _default_runner():
    from . import main
    main.main()


def run(runner=None):
    import os
    SGMApp(runner).run(mouse=os.environ.get("SGM_MOUSE", "on") != "off")
