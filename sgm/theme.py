"""The app's colors.

They follow the active Omarchy theme: the colors.toml that Omarchy rewrites on every theme switch.
Without one, or with SGM_THEME=classic, SGM's own palette is used. Pure functions, no Textual here:
tui.py applies the result and watches the file for changes."""
import os
import re
from pathlib import Path

from . import config

# SGM's own palette. Its keys are every color role the app uses.
CLASSIC = {
    "ACCENT": "#d97757", "HILITE": "#d97757", "VIOLET": "#c678dd", "BLUE": "#61afef", "GREEN": "#98c379",
    "YELLOW": "#e5c07b", "RED": "#e06c75", "CYAN": "#56b6c2",
    "DIALOGUE": "#e6c99a", "ADVISOR": "italic #56b6c2", "THOUGHT": "#b392d6",
    "BRIGHT": "#ffffff", "TEXT": "#c8c8c8", "SOFT": "#abb2bf", "DIM": "#8a8a8a", "HINT": "#666666", "FAINT": "#5c5c5c",
    "PANEL": "#1c1c1c", "BAR_BG": "#262626", "TRACK": "#3a3a3a", "LINE": "#444444", "BORDER": "#555555",
}
COLOR_LINE = re.compile(r"""^\s*([\w-]+)\s*=\s*["']?(#[0-9a-fA-F]{6})\b""", re.M)
# Older themes name things differently (or only name the terminal's 16 colors). Omarchy's own resolver
# (omarchy-theme-color) maps them the same way.
ALIASES = {"background": ("bg", "color0"), "foreground": ("fg", "color7"), "bright_foreground": ("bright_fg", "color15"),
           "red": ("color1",), "green": ("color2",), "yellow": ("color3",), "blue": ("color4",),
           "magenta": ("purple", "color5"), "cyan": ("color6",), "accent": ("blue", "color4")}


def blend(c1, c2, t):
    """The color part way (t from 0 to 1) from c1 to c2."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def contrast(c1, c2):
    """How well two colors stand apart, by the usual (WCAG) measure: 1 is identical, 21 is black on white.
    Text wants 4.5 or more."""
    def luminance(c):
        rgb = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in rgb)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    low, high = sorted((luminance(c1), luminance(c2)))
    return (high + 0.05) / (low + 0.05)


def readable(color, bg, fg, ratio=4.5):
    """`color`, moved toward the foreground just far enough to be read on the background."""
    return next((c for c in (blend(color, fg, i / 20) for i in range(21)) if contrast(c, bg) >= ratio), fg)


def colorless(color):
    """True for a gray: a theme of grays cannot mark anything by its hue."""
    rgb = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    return max(rgb) - min(rgb) < 24


def read_colors(path):
    """The colors a theme file names, as {name: "#rrggbb"}. Empty when the file is missing or names no
    background and foreground (then nothing can be built from it)."""
    try:
        c = {k: v.lower() for k, v in COLOR_LINE.findall(Path(path).read_text())}
    except (OSError, UnicodeDecodeError):
        return {}
    for name, others in ALIASES.items():
        found = next((c[o] for o in (name, *others) if o in c), None)
        if found:
            c[name] = found
    return c if "background" in c and "foreground" in c else {}


def palette(c):
    """SGM's color roles, from a theme's colors. Colors used for text are moved toward the foreground
    until they can be read on the background, so a dark or colorless theme still reads well."""
    bg, fg = c["background"], c["foreground"]
    bright = c.get("bright_foreground", fg)
    p = {role: readable(c.get(name) or fg, bg, fg)
         for role, name in (("ACCENT", "accent"), ("VIOLET", "magenta"), ("BLUE", "blue"), ("GREEN", "green"),
                            ("YELLOW", "yellow"), ("RED", "red"), ("CYAN", "cyan"))}
    # In a theme of grays, what must stand out (your choice in a menu, spoken words, the advisor, a good
    # roll, a full HP bar) is brighter than the plain text instead of a different hue.
    p["GREEN"] = bright if colorless(p["GREEN"]) else p["GREEN"]
    p["HILITE"] = bright if colorless(p["ACCENT"]) else p["ACCENT"]
    p["DIALOGUE"] = bright if colorless(p["YELLOW"]) else readable(blend(p["YELLOW"], bright, 0.3), bg, fg)
    p["ADVISOR"] = "italic " + (bright if colorless(p["CYAN"]) else p["CYAN"])
    p["THOUGHT"] = readable(blend(p["VIOLET"], fg, 0.3), bg, fg)
    p["BRIGHT"] = bright
    for role, t in (("TEXT", 0.1), ("SOFT", 0.2), ("DIM", 0.42), ("HINT", 0.6), ("FAINT", 0.66)):
        p[role] = blend(fg, bg, t)             # text, from full strength down to barely there
    for role, t in (("PANEL", 0.05), ("BAR_BG", 0.1), ("TRACK", 0.19), ("LINE", 0.24), ("BORDER", 0.33)):
        p[role] = blend(bg, fg, t)             # surfaces and lines, from the background up
    return p


def load():
    """The active theme's palette, or None when there is no usable theme (or SGM_THEME=classic)."""
    c = read_colors(config.THEME_FILE) if config.THEME != "classic" else {}
    return palette(c) if c else None


def signature():
    """Changes whenever the theme file does. None while there is no file (also for a moment in the
    middle of a theme switch, when Omarchy swaps the folder)."""
    try:
        st = os.stat(config.THEME_FILE)
    except OSError:
        return None
    return st.st_mtime_ns, st.st_ino, st.st_size


def name():
    """The active Omarchy theme's name ("Tokyo Night"), from the theme.name file beside its folder."""
    try:
        n = (Path(config.THEME_FILE).parent.parent / "theme.name").read_text().strip()
    except (OSError, UnicodeDecodeError):
        n = ""
    return n.replace("-", " ").title() or "Omarchy"
