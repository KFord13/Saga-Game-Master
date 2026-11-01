"""Wiki research for SGM: download pages, link them to story cards, fact-check cards, and
research unknown names mid-game.

Works with any MediaWiki site (Fandom wikis are MediaWiki), through its public api.php.
Be polite: one request at a time with a delay (config.WIKI_DELAY).

Files per world (worlds/<id>/):
  wiki_cache/*.json   downloaded pages (title, revision id, plain text)
  wiki_index.json     which card is linked to which page, and the link status
  proposals.json      suggested card corrections waiting for your approval
Nothing in cards.json changes until you accept a proposal in `wiki review`.
"""
import difflib
import json
import re
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote

import httpx

from . import config, llm, world


# ---------------------------------------------------------------- HTML -> text
SKIP_CLASSES = ("navbox", "toc", "mw-editsection", "reference", "noprint", "printfooter",
                "catlinks", "mw-references", "gallery", "wikia-gallery")
BLOCK = {"p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "table",
         "section", "aside", "dt", "dd", "figure"}
VOID = {"br", "img", "hr", "meta", "link", "input", "wbr", "source", "area", "col"}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.stack, self.skip = [], [], 0

    def handle_starttag(self, tag, attrs):
        cls = dict(attrs).get("class") or ""
        if tag in VOID:
            if tag == "br" and not self.skip:
                self.parts.append("\n")
            return
        should_skip = tag in ("script", "style", "noscript") or any(s in cls for s in SKIP_CLASSES)
        self.stack.append((tag, should_skip))
        if should_skip:
            self.skip += 1
        if not self.skip:
            if tag in BLOCK:
                self.parts.append("\n")
            if tag == "li":
                self.parts.append("- ")

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                self.skip -= sum(1 for _, s in self.stack[i:] if s)
                del self.stack[i:]
                break
        if tag in BLOCK and not self.skip:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def html_to_text(html):
    p = _Text()
    p.feed(html)
    p.close()
    text = "".join(p.parts).replace("\u00a0", " ")
    text = re.sub(r"\[edit\]|\[ ?\d+ ?\]", "", text)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.split("\n")]
    text = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


# ---------------------------------------------------------------- client
def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def cache_slug(title):
    return re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:80] or "page"


class Wiki:
    def __init__(self, base, cache_dir, transport=None):
        self.base = base.rstrip("/")
        self.cache_dir = Path(cache_dir)
        self.client = httpx.Client(headers={"User-Agent": config.USER_AGENT}, timeout=config.WIKI_TIMEOUT,
                                   follow_redirects=True, transport=transport)
        self._last = 0.0

    def _get(self, params):
        wait = config.WIKI_DELAY - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        r = self.client.get(f"{self.base}/api.php", params={**params, "format": "json"})
        self._last = time.time()
        r.raise_for_status()
        return r.json()

    def search(self, query, limit=5):
        data = self._get({"action": "query", "list": "search", "srsearch": query, "srlimit": limit})
        return [h["title"] for h in data.get("query", {}).get("search", [])]

    def fetch(self, title):
        """Download one page. Returns a dict, or None if the page does not exist."""
        data = self._get({"action": "parse", "page": title, "prop": "text|revid|categories",
                          "redirects": 1, "disablelimitreport": 1, "disabletoc": 1})
        if "error" in data or "parse" not in data:
            return None
        p = data["parse"]
        raw = p.get("text", "")
        if isinstance(raw, dict):
            raw = raw.get("*", "")
        cats = " ".join(c.get("*", c.get("category", "")) for c in p.get("categories", [])).lower()
        text = html_to_text(raw)
        return {"title": p["title"], "rev": p.get("revid"), "text": text[:config.WIKI_MAX_CHARS],
                "url": f"{self.base}/wiki/{quote(p['title'].replace(' ', '_'))}",
                "disambiguation": "disambig" in cats or "may refer to" in text[:300].lower(),
                "fetched_at": now()}

    # ---- cache ----
    def save_page(self, page):
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        (self.cache_dir / f"{cache_slug(page['title'])}.json").write_text(json.dumps(page, ensure_ascii=False))

    def cached(self, title):
        f = self.cache_dir / f"{cache_slug(title)}.json"
        return json.loads(f.read_text()) if f.exists() else None


def wiki_for(meta, wid):
    base = (meta.get("wiki") or {}).get("base")
    if not base:
        raise SystemExit(f"world.json for '{wid}' has no wiki.base set.")
    return Wiki(base, world.world_dir(wid) / "wiki_cache")


def norm_tokens(s):
    return set(re.findall(r"[a-z0-9]+", s.lower()))


def titles_match(name, title):
    a, b = norm_tokens(name), norm_tokens(title)
    return bool(a) and bool(b) and (a <= b or b <= a)


# ---------------------------------------------------------------- index files
def _load(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def _save(path, data):
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False))


def index_path(wid):
    return world.world_dir(wid) / "wiki_index.json"


def proposals_path(wid):
    return world.world_dir(wid) / "proposals.json"


def candidates(card):
    out = []
    for q in [card["name"]] + card["keywords"][:3]:
        if q and q.lower() not in [o.lower() for o in out]:
            out.append(q)
    return out


def find_page(wiki, card):
    """Try the card's name and keywords as page titles (redirects handled by the wiki), then a
    search. Search hits are only trusted when the titles clearly match; otherwise the card is
    left 'unresolved' with candidates for you to pick from."""
    for q in candidates(card)[:3]:
        page = wiki.fetch(q)
        if page and not page["disambiguation"]:
            return page, "ok", []
    hits = wiki.search(card["name"], 5)
    for h in hits:
        if titles_match(card["name"], h):
            page = wiki.fetch(h)
            if page and not page["disambiguation"]:
                return page, "ok", hits
    return None, "unresolved", hits


# ---------------------------------------------------------------- sync
def sync(wid, kinds=None, limit=None, refetch=False, out=print):
    meta, cards = world.load_world(wid)
    wiki = wiki_for(meta, wid)
    idx = _load(index_path(wid), {})
    todo = [c for c in cards if c["canon"] and c.get("triggered") and not c.get("deprecated")
            and (not kinds or c["kind"] in kinds)]
    todo = [c for c in todo if refetch or idx.get(c["id"], {}).get("status") != "ok"]
    if limit:
        todo = todo[:limit]
    out(f"Syncing {len(todo)} cards from {wiki.base} (Ctrl+C is safe: progress is saved, re-run to resume)")
    errors = 0
    done = 0
    try:
        for i, c in enumerate(todo, 1):
            try:
                page, status, hits = find_page(wiki, c)
                errors = 0
            except (httpx.HTTPError, ValueError) as e:
                errors += 1
                out(f"  [{i}/{len(todo)}] {c['name']}: network error ({e})")
                idx[c["id"]] = {"status": "error", "checked_at": now()}
                if errors >= 3:
                    out("Three network errors in a row. Check your connection and the wiki address, then re-run.")
                    break
                continue
            if page:
                wiki.save_page(page)
                idx[c["id"]] = {"status": "ok", "title": page["title"], "rev": page["rev"],
                                "checked_at": now()}
                done += 1
                out(f"  [{i}/{len(todo)}] {c['name']} -> {page['title']}")
            else:
                idx[c["id"]] = {"status": "unresolved", "candidates": hits, "checked_at": now()}
                out(f"  [{i}/{len(todo)}] {c['name']}: no confident match (candidates: {', '.join(hits[:3]) or 'none'})")
            if i % 10 == 0:
                _save(index_path(wid), idx)
    finally:
        _save(index_path(wid), idx)
    unresolved = [k for k, v in idx.items() if v["status"] == "unresolved"]
    out(f"Linked {done} cards this run. {len(unresolved)} unresolved overall. "
        f"Fix one with: python -m sgm wiki link {wid} \"Card Name\" \"Wiki Page Title\"")
    return idx


def link(wid, card_name, title, out=print):
    meta, cards = world.load_world(wid)
    card = next((c for c in cards if c["name"].lower() == card_name.lower()), None)
    if not card:
        raise SystemExit(f"No card named '{card_name}' in {wid}.")
    wiki = wiki_for(meta, wid)
    page = wiki.fetch(title)
    if not page:
        raise SystemExit(f"The wiki has no page called '{title}'.")
    wiki.save_page(page)
    idx = _load(index_path(wid), {})
    idx[card["id"]] = {"status": "ok", "title": page["title"], "rev": page["rev"], "checked_at": now()}
    _save(index_path(wid), idx)
    out(f"Linked '{card['name']}' to '{page['title']}'.")


# ---------------------------------------------------------------- verify
VERIFY_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["ok", "update"]},
        "updated_text": {"type": "string"},
        "changes": {"type": "array", "items": {"type": "string"}},
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
    },
    "required": ["verdict", "updated_text", "changes", "confidence"],
}

VERIFY_PROMPT = """You fact-check lore cards for a text roleplaying game against the official wiki.
You get the CURRENT CARD and the WIKI PAGE text. The wiki is the source of truth for canon facts.
Rules:
- Fix only things the wiki clearly contradicts. Add important canon facts the card lacks (who the character is, affiliation, species, key abilities, current status).
- Keep game content that is not canon facts: Existence Value / EP numbers, rank labels, and game rules stay as they are unless the wiki states a different official figure.
- Never invent anything. If the wiki does not say it, do not write it.
- Keep the card's existing style and stay under {limit} characters.
- Write the card as of this story point: {cutoff}. Do not reveal events after that point.
- If the card is already accurate, answer verdict "ok" and repeat the card text unchanged.
- "changes" is a short list of what you changed and why. confidence is how sure you are.
Reply with JSON only."""


def unverified_numbers(new, old, wiki_text):
    """Numbers with 3+ digits in the new text that appear in neither the old card nor the wiki."""
    known = set(re.findall(r"\d[\d,]{2,}", old + " " + wiki_text))
    return [n for n in re.findall(r"\d[\d,]{2,}", new) if n not in known]


def verify_card(card, page, cutoff):
    msgs = [{"role": "system", "content": VERIFY_PROMPT.format(limit=1400, cutoff=cutoff)},
            {"role": "user", "content": f"CURRENT CARD ({card['name']}, {card['kind']}):\n{card['text']}\n\n"
                                        f"WIKI PAGE ({page['title']}):\n{page['text']}"}]
    return llm.json_chat(msgs, VERIFY_SCHEMA, temperature=0.1)


def verify(wid, kinds=None, limit=None, only=None, out=print):
    meta, cards = world.load_world(wid)
    wiki = wiki_for(meta, wid)
    idx = _load(index_path(wid), {})
    props = _load(proposals_path(wid), {})
    cutoff = meta.get("canon_cutoff", "latest canon")
    err = llm.check()
    if err:
        raise SystemExit(err)
    todo = []
    for c in cards:
        info = idx.get(c["id"], {})
        if info.get("status") != "ok" or not c["canon"] or c.get("deprecated"):
            continue
        if only and c["name"].lower() != only.lower():
            continue
        if kinds and c["kind"] not in kinds:
            continue
        if not only and (props.get(c["id"], {}).get("rev") == info.get("rev") or c.get("verified_at") and c.get("wiki_rev") == info.get("rev")):
            continue  # already checked against this revision
        todo.append(c)
    if limit:
        todo = todo[:limit]
    out(f"Checking {len(todo)} cards with {config.MODEL} (this is slow on a laptop GPU; Ctrl+C is safe)")
    try:
        for i, c in enumerate(todo, 1):
            info = idx[c["id"]]
            page = wiki.cached(info["title"])
            if not page:
                out(f"  [{i}/{len(todo)}] {c['name']}: page not in cache, run sync first")
                continue
            res = verify_card(c, page, cutoff)
            if not res:
                out(f"  [{i}/{len(todo)}] {c['name']}: the model did not return usable JSON, skipped")
                continue
            new = res["updated_text"].strip()
            changed = res["verdict"] == "update" and new and new != c["text"].strip()
            note = ""
            if changed:
                bad = unverified_numbers(new, c["text"], page["text"])
                if len(new) > 1500:
                    changed, note = False, "proposal too long, dropped"
                elif bad:
                    note = f" (warning: numbers not found in card or wiki: {', '.join(bad[:4])})"
            props[c["id"]] = {"status": "pending" if changed else "ok", "card": c["name"], "old": c["text"],
                              "new": new if changed else c["text"], "changes": res["changes"],
                              "confidence": res["confidence"], "wiki_title": page["title"], "rev": info.get("rev"),
                              "url": page["url"], "warning": note.strip()}
            out(f"  [{i}/{len(todo)}] {c['name']}: {'proposes changes' if changed else 'looks accurate'}{note}")
            _save(proposals_path(wid), props)
    finally:
        _save(proposals_path(wid), props)
    pend = sum(1 for p in props.values() if p["status"] == "pending")
    out(f"{pend} proposals waiting. Review them with: python -m sgm wiki review {wid}")


# ---------------------------------------------------------------- review
def review(wid, input_fn=input, out=print):
    meta, cards = world.load_world(wid)
    props = _load(proposals_path(wid), {})
    by_id = {c["id"]: c for c in cards}
    pend = [(k, p) for k, p in props.items() if p["status"] == "pending" and k in by_id]
    if not pend:
        out("Nothing to review.")
        return
    out(f"{len(pend)} proposals. [a]ccept  [r]eject  [s]kip  [q]uit")
    for n, (cid, p) in enumerate(pend, 1):
        out("\n" + "=" * 72)
        out(f"{n}/{len(pend)}  {p['card']}   (confidence: {p['confidence']})")
        out(f"Source: {p['url']}  (revision {p['rev']})")
        if p["warning"]:
            out("WARNING:" + p["warning"])
        out("Changes: " + "; ".join(p["changes"]))
        out("\n--- diff (old -> new) ---")
        for line in difflib.unified_diff(p["old"].split("\n"), p["new"].split("\n"), lineterm="", n=0):
            if not line.startswith(("---", "+++", "@@")):
                out(line)
        while True:
            a = input_fn("[a/r/s/q] ").strip().lower()
            if a in ("a", "r", "s", "q"):
                break
        if a == "q":
            break
        if a == "s":
            continue
        if a == "a":
            c = by_id[cid]
            c.setdefault("text_original", c["text"])
            c["text"] = p["new"]
            c["wiki_title"], c["wiki_rev"], c["verified_at"] = p["wiki_title"], p["rev"], now()
            p["status"] = "accepted"
            world.write_cards(wid, cards)
        else:
            p["status"] = "rejected"
        _save(proposals_path(wid), props)
    out("\nDone. Existing saves keep their own copy of the cards. Update one with: python -m sgm refresh SLOT")


# ---------------------------------------------------------------- mid-game research
KINDS = ["character", "location", "faction", "race", "skill", "item", "lore"]
CARD_SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "kind": {"type": "string", "enum": KINDS},
        "keywords": {"type": "array", "items": {"type": "string"}},
        "text": {"type": "string"},
    },
    "required": ["name", "kind", "keywords", "text"],
}
CARD_PROMPT = """Turn this wiki page into a compact story card for a text roleplaying game.
Write plain prose, about 80 to 150 words, under 900 characters: who or what it is, key traits, affiliation, abilities, and current status.
Use only facts stated in the page. Write as of this story point: {cutoff}.
keywords: 2 to 5 lowercase names people would use to refer to it.
Reply with JSON only."""


def make_card(page, cutoff, source_label="wiki"):
    msgs = [{"role": "system", "content": CARD_PROMPT.format(cutoff=cutoff)},
            {"role": "user", "content": f"PAGE: {page['title']}\n{page['text']}"}]
    res = llm.json_chat(msgs, CARD_SCHEMA, temperature=0.1) or {}
    text = (res.get("text") or "").strip() or page["text"][:800]
    name = (res.get("name") or page["title"]).strip()
    kws = [k.strip().lower() for k in res.get("keywords", []) if k.strip()] or [name.lower()]
    kind = res.get("kind") if res.get("kind") in KINDS else "lore"
    return {"id": f"auto:{cache_slug(page['title'])}", "name": name, "kind": kind, "keywords": kws,
            "text": text[:1200], "blurb": "", "canon": True, "chargen": False, "triggered": True,
            "always": False, "stats": None, "source": f"{source_label}:{page['title']}",
            "wiki_title": page["title"], "wiki_rev": page["rev"], "verified_at": now(),
            "deprecated": False, "companion_of": None}


def research(save, query, interactive=True, input_fn=input, out=print, wiki=None):
    """Look a name up on the wiki and add a card to this save. Returns the card or None."""
    meta = save.meta()
    wiki = wiki or wiki_for(meta, meta["id"])
    try:
        page = wiki.cached(query) or wiki.fetch(query)
        if (not page or page["disambiguation"]) and interactive:
            hits = wiki.search(query, 5)
            if not hits:
                out("No wiki results.")
                return None
            for i, h in enumerate(hits):
                out(f"  {i}) {h}")
            pick = input_fn("Which page? (number, or Enter to cancel): ").strip()
            if not pick.isdigit() or int(pick) >= len(hits):
                return None
            page = wiki.fetch(hits[int(pick)])
        if not page or page["disambiguation"]:
            return None
    except httpx.HTTPError as e:
        out(f"[could not reach the wiki: {e}]")
        return None
    wiki.save_page(page)
    card = make_card(page, meta.get("canon_cutoff", "latest canon"))
    save.add_card(card, auto=True)
    out(f"[researched: added card '{card['name']}' from {page['url']}]")
    return card
