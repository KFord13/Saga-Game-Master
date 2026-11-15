"""One SQLite file per save slot. Every turn stores a full state snapshot,
which is what makes /undo and /retry trivial. Each save carries its own copy of the
world rules and story cards, so editing a world pack never silently changes a save."""
import json
import sqlite3

from . import config
from .cards import CardIndex

SCHEMA = """
CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS cards (id TEXT PRIMARY KEY, auto INTEGER DEFAULT 0, data TEXT);
CREATE TABLE IF NOT EXISTS turns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    player_input TEXT, engine_text TEXT, narration TEXT, state_after TEXT);
CREATE TABLE IF NOT EXISTS ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    turn_id INTEGER, clock INTEGER, location TEXT, text TEXT);
"""


def slot_path(n):
    return config.SAVE_DIR / f"slot{n}.db"


def delete_slot(n):
    slot_path(n).unlink(missing_ok=True)


def slot_summary(n):
    if not slot_path(n).exists():
        return None
    try:
        s = Save(n)
        st, count = s.state(), s.turn_count()
        s.close()
        p = st["player"]
        return f"{p['name']}, {p['race']} Lv {p['level']} | {st['story']} | {count} turns"
    except Exception:
        return "(unreadable save)"


class Save:
    def __init__(self, slot):
        config.SAVE_DIR.mkdir(parents=True, exist_ok=True)
        self.slot = slot
        self.db = sqlite3.connect(slot_path(slot))
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self._index = None

    def close(self):
        self.db.close()

    # ---- setup ----
    def init_new(self, state, intro, meta, cards):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO kv VALUES ('state0', ?)", (json.dumps(state),))
            self.db.execute("INSERT OR REPLACE INTO kv VALUES ('intro', ?)", (intro,))
            self.db.execute("INSERT OR REPLACE INTO kv VALUES ('meta', ?)", (json.dumps(meta),))
            for c in cards:
                self.db.execute("INSERT OR REPLACE INTO cards VALUES (?, 0, ?)",
                                (c["id"], json.dumps(c, ensure_ascii=False)))

    def get_kv(self, key):
        row = self.db.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def set_kv(self, key, value):
        """Keep one value for this save, outside the turns, so /undo and /retry leave it alone (the Author's
        Note, Plot Essentials, your notebook). None removes it."""
        with self.db:
            if value is None:
                self.db.execute("DELETE FROM kv WHERE key=?", (key,))
            else:
                self.db.execute("INSERT OR REPLACE INTO kv VALUES (?, ?)", (key, value))

    def meta(self):
        return json.loads(self.get_kv("meta"))

    def set_meta(self, meta):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO kv VALUES ('meta', ?)", (json.dumps(meta),))

    # ---- state ----
    def state(self):
        row = self.db.execute("SELECT state_after FROM turns ORDER BY id DESC LIMIT 1").fetchone()
        return json.loads(row[0] if row else self.get_kv("state0"))

    def update_state(self, state):
        """Overwrite the current snapshot (used by commands that change state outside a turn)."""
        with self.db:
            row = self.db.execute("SELECT id FROM turns ORDER BY id DESC LIMIT 1").fetchone()
            if row:
                self.db.execute("UPDATE turns SET state_after=? WHERE id=?", (json.dumps(state), row["id"]))
            else:
                self.db.execute("INSERT OR REPLACE INTO kv VALUES ('state0', ?)", (json.dumps(state),))

    def turn_count(self):
        return self.db.execute("SELECT COUNT(*) FROM turns").fetchone()[0]

    def add_turn(self, player_input, engine_text, narration, state, events):
        with self.db:
            cur = self.db.execute(
                "INSERT INTO turns (player_input, engine_text, narration, state_after) VALUES (?,?,?,?)",
                (player_input, engine_text, narration, json.dumps(state)))
            for clock, location, text in events:
                self.db.execute(
                    "INSERT INTO ledger (turn_id, clock, location, text) VALUES (?,?,?,?)",
                    (cur.lastrowid, clock, location, text))

    def undo(self):
        """Remove the last turn. Returns its player_input, or None if there is none."""
        row = self.db.execute("SELECT id, player_input FROM turns ORDER BY id DESC LIMIT 1").fetchone()
        if not row:
            return None
        with self.db:
            self.db.execute("DELETE FROM ledger WHERE turn_id=?", (row["id"],))
            self.db.execute("DELETE FROM turns WHERE id=?", (row["id"],))
        return row["player_input"]

    def turns(self):
        """Every turn, oldest first: what was typed, the engine lines, the narration and the state after it."""
        return [dict(r) for r in self.db.execute(
            "SELECT player_input, engine_text, narration, state_after FROM turns ORDER BY id")]

    def recent(self, n):
        rows = self.db.execute(
            "SELECT player_input, narration FROM turns ORDER BY id DESC LIMIT ?", (n,)).fetchall()
        return [dict(r) for r in reversed(rows)]

    # ---- cards ----
    def cards(self):
        return [json.loads(r["data"]) for r in self.db.execute("SELECT data FROM cards")]

    def index(self):
        if self._index is None:
            self._index = CardIndex(self.cards())
        return self._index

    def add_card(self, card, auto=True):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO cards VALUES (?, ?, ?)",
                            (card["id"], 1 if auto else 0, json.dumps(card, ensure_ascii=False)))
        self._index = None

    def refresh_from_pack(self, meta, pack_cards):
        """Replace pack cards with the latest versions. Cards the game researched itself
        (auto=1) are kept."""
        ids = {c["id"] for c in pack_cards}
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO kv VALUES ('meta', ?)", (json.dumps(meta),))
            for r in self.db.execute("SELECT id FROM cards WHERE auto=0").fetchall():
                if r["id"] not in ids:
                    self.db.execute("DELETE FROM cards WHERE id=?", (r["id"],))
            for c in pack_cards:
                self.db.execute("INSERT OR REPLACE INTO cards VALUES (?, 0, ?)",
                                (c["id"], json.dumps(c, ensure_ascii=False)))
        self._index = None
