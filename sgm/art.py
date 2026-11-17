"""ASCII art: a picture for each kind of place, a portrait for each kind of race, and art for the big moments.
Every piece is original, at most 36 columns wide, and generic (no world-specific names): the engine picks one
from words in the place's name, summary and features, or in the race's name. Colors are roles from theme.py.
Each piece ends with its closing quotes on a line of their own: a picture may end in a backslash."""
import re

PLACES = {   # kind -> (words that pick it, color role, art); the first kind that matches wins
    "heaven": ("heaven|star palace|celestial|sky|cloud", "VIOLET", r"""
   .   *    .   +    .    *   .
 *    .   _______   .   +   .
    .    /   *   \    *   .
 +    . |  *   .  | .    *
   *     \_______/   +   .   *
"""),
    "ice": ("ice|frost|snow|frozen|glacier|winter", "CYAN", r"""
     *    .    *     .    *
  .      /\    *    /\      .
     *  /  \   .   /  \  *
  .    / /\ \     / /\ \    .
  ____/_/__\_\___/_/__\_\_____
"""),
    "dungeon": ("labyrinth|dungeon|floor|tunnel|catacomb|crypt|maze", "VIOLET", r"""
  ____________________________
 |  ___     ______    ____    |
 | |   |___|      |__|    |   |
 | |_   ____   ____   ___ |   |
 |   |_|   |__|    |_|  |_|   |
 |______[ further down ]______|
"""),
    "cave": ("cave|cavern|grotto|hollow|burrow|den", "SOFT", r"""
     ________________________
    /  .    _.-~~-._    .    \
   /   _.-~        ~-._    .  \
  |  /    .    ~~    .   \     |
  |_/__________________________|
"""),
    "demon": ("demon|infernal|abyss|hell", "RED", r"""
    )    (     )    (     )
   (  )   )  (   )  )  (   )
  _/\_/\_/\/\_/\__/\_/\/\_/\_
 |  ^   ^   ^   ^   ^   ^    |
 |___/\_____/\_____/\________|
"""),
    "temple": ("temple|shrine|church|cathedral|holy|sacred|sanctum", "YELLOW", r"""
               +
              / \
             /   \
        ____/_____\____
       |  |  |  _  |  |  |
       |__|__|_| |_|__|__|
"""),
    "castle": ("castle|palace|fortress|keep|citadel|throne|royal", "ACCENT", r"""
     |>                  |>
    _|_    _   _   _    _|_
   |   |__| |_| |_| |__|   |
   |   _    _   __   _    _|
   |  |_|  |_| |  | |_|  |_|
   |___________|__|__________|
"""),
    "city": ("city|capital|kingdom|empire|nation|dynasty|metropolis|market|guild|plaza|square|street", "YELLOW", r"""
         |>          |>
    _   _|_   _   _ _|_   _
   | |_|   |_| |_| |   |_| |
   | _  _   _  _   _  _   _|
   ||_||_| |_||_| |_||_| |_|
  _|_______|_______|_______|_
"""),
    "village": ("village|hamlet|settlement|farm|hut|camp", "GREEN", r"""
        ~            ~
      /\    ~      /\
     /  \    /\   /  \
    /____\  /  \ /____\
    | [] | /____\| [] |
  __|____|_| [] |_|____|__
"""),
    "sea": ("sea|harbor|harbour|port|coast|shore|beach|ocean|lake|river|dock", "BLUE", r"""
             |\
             | \       ,
             |__\     /|\
        _____|___|___/_|_\__
   ~~~~~\__________________/~~~~
    ~~~~~~~~~~~~~~~~~~~~~~~~~~~~
"""),
    "desert": ("desert|sand|dune|waste|barren", "YELLOW", r"""
        \   |   /
      --    O    --         .
        /   |   \      _/\_
    ~~~~~~~~~~~~~  __/      \__
  ~~~~       ~~~~~~~~~~~~~~~~~~~
"""),
    "mountain": ("mountain|peak|cliff|pass|ridge|canaat|hill", "SOFT", r"""
              /\
         /\  /  \     /\
        /  \/ /\ \   /  \
       /   / /  \ \_/    \
      /___/_/____\_\______\
"""),
    "forest": ("forest|wood|jungle|grove|tree|clearing|wild", "GREEN", r"""
     /\        /\        /\
    /  \  /\  /  \  /\  /  \
   /    \/  \/    \/  \/    \
  /  /\  \  /  /\  \  /  /\  \
     ||    ||    ||    ||  ||
"""),
}
PLACE_DEFAULT = ("GREEN", r"""
                   .   '   .
       ___            ,
    __/   \__    _,-'`'-._
   /         \__/         \__
  ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
""")

RACES = {   # kind -> (words in the race's name, art)
    "slime": ("slime", r"""
     ______
   /        \
  |  o    o  |
  |    __    |
   \________/
"""),
    "wolf": ("wolf|fox|hound|beast|lycan", r"""
    /\     /\
   /  \___/  \
  |  o     o  |
   \    v    /
    \_______/
"""),
    "dragon": ("dragon|newt|lizard|wyvern|serpent", r"""
    /\_/\   __
   ( o o ) / /
    > ^ < / /
   /|   |/_/
    ^   ^
"""),
    "insect": ("insect|insectar|spider|bug", r"""
   \       /
    \(o_o)/
    /(   )\
   /  ) (  \
"""),
    "winged": ("harpy|tengu|angel|bird|fairy|pixie", r"""
  \\         //
   \\  (o)  //
    \\ /|\ //
       / \
"""),
    "goblin": ("goblin|goblina|hobgoblin", r"""
   /\_____/\
  (  o   o  )
   \   ^   /
   /|=====|\
    |     |
"""),
    "orc": ("orc", r"""
   ,-------,
  (  o   o  )
   \ '   ' /
   /|#####|\
    |     |
"""),
    "giant": ("giant", r"""
    _______
   ( O   O )
   |   ^   |
  /|=======|\
  ||       ||
"""),
    "demon": ("demon|devil|oni|kijin|ogre|vampire|diable|daemon", r"""
   \\       //
    ( o   o )
     \  v  /
    /|vvvvv|\
     |     |
"""),
    "elf": ("elf|elves|sage|saint", r"""
   <\_____/>
    ( o o )
     \ - /
    /|   |\
     |   |
"""),
    "dwarf": ("dwarf", r"""
     _____
    ( o o )
   {|||||||}
   /|=====|\
    |_____|
"""),
    "spirit": ("spirit|ghost|wraith|primordial|manas", r"""
     .-~~~-.
    ( o   o )
     )  ~  (
    (       )
     `~-~-~'
"""),
}
RACE_DEFAULT = r"""
     ___
    (o o)
     \-/
   --|=|--
     / \
"""

EVENTS = {   # a big moment -> (art, sparkle characters for the twinkle, or "")
    "evolution": (r"""
  ✦                          ✦
     ╔════════════════════╗
     ║  E V O L U T I O N ║
     ╚════════════════════╝
  ·                          ·
""", "✦✧·*+"),
    "named": (r"""
        .-~~~~~~~~~~~~~~-.
       (  a name is given  )
        `-~~~~~~~~~~~~~~-'
""", "✦·*"),
    "level": (r"""
            /\
           /  \
          /_  _\
            ||
""", "+·"),
    "quest": (r"""
    ________________________
   /  \                     \
  |    |       QUEST         |
   \__/|_____________________/
""", ""),
    "done": (r"""
    ________________________
   /  \                     \
  |    |   ✓  COMPLETE       |
   \__/|_____________________/
""", "✦·"),
    "victory": (r"""
    \\          //
     \\        //
      \\      //
       \\    //
        >\\//<
       //    \\
""", ""),
    "fallen": (r"""
       ________
      /        \
     |  R.I.P.  |
     |          |
    _|__________|_
""", ""),
    "critical": (r"""
      \    |    /
    ---  \ | /  ---
    ----   *   ----
    ---  / | \  ---
      /    |    \
""", ""),
}


def lines(art):
    return art.strip("\n").split("\n")


def _pick(table, text):
    text = (text or "").lower()
    return next((k for k, v in table.items() if re.search(r"\b(?:" + v[0] + r")", text)), None)


def place_art(location, scene=None):
    """(kind, color role, art lines) for a place: chosen by its name first, then its summary and features."""
    sc = scene or {}
    kind = (_pick(PLACES, location)
            or _pick(PLACES, " ".join([sc.get("summary", ""), *sc.get("features", [])])))
    role, art = PLACES[kind][1:] if kind else PLACE_DEFAULT
    return kind or "open", role, lines(art)


def race_art(race):
    kind = _pick(RACES, race)
    return lines(RACES[kind][1] if kind else RACE_DEFAULT)


def beside(left, right, gap=3):
    """Two blocks of lines side by side (the portrait next to the sheet's first lines)."""
    width = max((len(x) for x in left), default=0)
    rows = max(len(left), len(right))
    left, right = left + [""] * (rows - len(left)), right + [""] * (rows - len(right))
    return [(a.ljust(width) + " " * gap + b).rstrip() for a, b in zip(left, right)]
