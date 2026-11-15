"""Story card index: finds cards by name and picks which ones go into the model's context.

Matching is whole-word and case-insensitive. Longer, rarer keywords score higher, and
words shared by many cards ("evolve", "rank") count for little, so generic words do not
flood the context. Words in what the PLAYER just typed count 3x versus older narration."""
import re
from collections import Counter

from . import config
from .scene import trim_sentence


KIND_ORDER = ["character", "race", "location", "evolution", "skill", "faction", "class", "age", "rule", "lore"]


def _rank(card):
    return KIND_ORDER.index(card["kind"]) if card["kind"] in KIND_ORDER else len(KIND_ORDER)


class CardIndex:
    def __init__(self, cards):
        self.cards = cards
        self.freq = Counter()
        for c in cards:
            for k in set(c["keywords"]):
                self.freq[k] += 1
        self.rx = {}
        for c in cards:
            keys = sorted({k for k in c["keywords"] if k}, key=len, reverse=True)
            if keys:
                self.rx[c["id"]] = re.compile(
                    r"(?<!\w)(?:" + "|".join(re.escape(k) for k in keys) + r")(?!\w)", re.I)
        self.by_id = {c["id"]: c for c in cards}
        self.by_name_all = {}
        for c in cards:
            self.by_name_all.setdefault(c["name"].lower(), []).append(c)
        self.companions = {}
        for c in cards:
            if c.get("companion_of"):
                self.companions.setdefault(c["companion_of"], []).append(c)
        self.by_name = {n: min(cs, key=_rank) for n, cs in self.by_name_all.items()}

    def _hits(self, c, text):
        rx = self.rx.get(c["id"])
        return {m.group(0).lower() for m in rx.finditer(text)} if rx else set()

    def find(self, name, kind=None):
        """Find a card by name or keyword. Several cards can share a name (a nation is both a
        location and a faction), so `kind` can ask for one kind, and without it people and places
        win over factions and rules."""
        n = (name or "").lower().strip()
        if not n or n == "none":
            return None
        same = [c for c in self.by_name_all.get(n, []) if kind in (None, c["kind"])]
        if same:
            return min(same, key=_rank)
        best, best_key = None, (0, 0)
        for c in self.cards:
            if kind not in (None, c["kind"]):
                continue
            for k in c["keywords"]:
                if k and (n == k or re.search(r"(?<!\w)" + re.escape(k) + r"(?!\w)", n)):
                    key = (len(k), -_rank(c))
                    if key > best_key:
                        best, best_key = c, key
        return best

    def select(self, user_text, recent_text, pinned_ids=()):
        """Return the text block of cards to inject this turn."""
        entries, used = [], 0
        seen = set()

        def add(c, limit=None):
            nonlocal used
            text = c["text"] if not limit else trim_sentence(c["text"], limit)
            entry = f"{c['name']} ({c['kind']}): {text}"
            if used + len(entry) > config.CARD_CHAR_BUDGET:
                return False
            entries.append(entry)
            used += len(entry)
            seen.add(c["id"])
            return True

        for c in self.cards:
            if c.get("always"):
                add(c)
        for cid in pinned_ids:
            if cid in self.by_id and cid not in seen:
                add(self.by_id[cid], config.PIN_CHAR_LIMIT)
        scored = []
        for c in self.cards:
            if c["id"] in seen or c.get("deprecated"):
                continue
            s = sum(len(k) / self.freq[k] * 3 for k in self._hits(c, user_text))
            s += sum(len(k) / self.freq[k] for k in self._hits(c, recent_text))
            if s > 0:
                scored.append((s, c))
        ranked = [c for _, c in sorted(scored, key=lambda x: -x[0])]
        for c in ranked:
            if c["id"] not in seen and not add(c):
                add(c, config.GIST_CHAR_LIMIT)     # no room for all of it: its opening still says who or what it is
        for c in ranked:  # ability cards attached to a character, lowest priority
            for comp in self.companions.get(c["id"], []):
                if comp["id"] not in seen:
                    add(comp)
        return "\n".join(entries)
