"""Command-line tools:  python -m sgm <command> ...   (no command starts the game)"""
import argparse

import json
import shutil
from pathlib import Path

from . import config, db, importer, wiki, world


def migrate(old_dir, out=print):
    """Copy your own world data (accepted card fixes, wiki downloads, imports) from an older SGM folder.
    The new version's rules in world.json are kept; settings you may have changed are carried over."""
    old = Path(old_dir).expanduser().resolve() / "worlds"
    if not old.is_dir():
        raise SystemExit(f"There is no worlds folder in {old_dir}.")
    for wd in sorted(p for p in old.iterdir() if p.is_dir() and (p / "world.json").exists()):
        new = config.WORLDS_DIR / wd.name
        if not new.exists():
            shutil.copytree(wd, new)
            out(f"{wd.name}: copied the whole world (it is not part of this version).")
            continue
        if (wd / "cards.json").exists():
            shutil.copy(new / "cards.json", new / "cards.shipped.json")
            shutil.copy(wd / "cards.json", new / "cards.json")
            out(f"{wd.name}: your cards.json copied (the version that shipped is kept as cards.shipped.json).")
        for name in ("wiki_index.json", "proposals.json"):
            if (wd / name).exists():
                shutil.copy(wd / name, new / name)
                out(f"{wd.name}: {name} copied.")
        if (wd / "wiki_cache").is_dir():
            shutil.copytree(wd / "wiki_cache", new / "wiki_cache", dirs_exist_ok=True)
            out(f"{wd.name}: wiki downloads copied ({len(list((wd / 'wiki_cache').glob('*.json')))} pages).")
        for b in wd.glob("cards.backup-*.json"):
            shutil.copy(b, new / b.name)
        o = json.loads((wd / "world.json").read_text())
        n = json.loads((new / "world.json").read_text())
        carried = [k for k in ("canon_cutoff", "wiki", "start_hour", "starting_kits", "quest_hubs", "encounters",
                                "shop_hubs", "price_list", "evolutions", "advisor_skills", "party")
                   if k in o and o[k] != n.get(k)]
        for k in carried:
            n[k] = o[k]
        (new / "world.json").write_text(json.dumps(n, indent=2, ensure_ascii=False))
        out(f"{wd.name}: world.json keeps the new rules" + (f"; carried over your settings: {', '.join(carried)}." if carried else "."))
    out("Done. Your saves live in ~/.local/share/sgm/saves and work with this version as they are.")


def run(argv):
    ap = argparse.ArgumentParser(prog="python -m sgm", description="Saga GameMaster tools")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("import-aid", help="import an AI Dungeon story card export into a world pack")
    p.add_argument("file")
    p.add_argument("--world", required=True, help="world id, e.g. tensura")

    sub.add_parser("worlds", help="list installed world packs")

    p = sub.add_parser("migrate", help="copy your world data (card fixes, wiki downloads) from an older SGM folder")
    p.add_argument("old_dir")

    p = sub.add_parser("refresh", help="copy the latest cards from the world pack into a save slot")
    p.add_argument("slot", type=int)

    w = sub.add_parser("wiki", help="wiki tools").add_subparsers(dest="wcmd", required=True)
    p = w.add_parser("test", help="check that the wiki connection works")
    p.add_argument("world")
    p.add_argument("page", nargs="?", default="Rimuru Tempest")
    p = w.add_parser("sync", help="download wiki pages and link them to cards")
    p.add_argument("world")
    p.add_argument("--kinds", help="comma list, e.g. character,location,faction")
    p.add_argument("--limit", type=int)
    p.add_argument("--refetch", action="store_true")
    p = w.add_parser("link", help="manually link a card to a wiki page")
    p.add_argument("world")
    p.add_argument("card")
    p.add_argument("title")
    p = w.add_parser("verify", help="have the local model fact-check cards against downloaded pages")
    p.add_argument("world")
    p.add_argument("--kinds")
    p.add_argument("--limit", type=int)
    p.add_argument("--only", help="check a single card by name")
    p = w.add_parser("review", help="accept or reject suggested corrections")
    p.add_argument("world")

    p = sub.add_parser("playtest", help="play the scripted scenarios against the real model and write a report")
    p.add_argument("scenarios", nargs="*", help="which ones, by number or part of the name (default: all)")
    p.add_argument("--quick", action="store_true", help="only the scenarios marked quick and the first 15 gold inputs")
    p.add_argument("--model", help="test this model as narrator and director (default: your settings)")
    p.add_argument("--director", help="test this model as the director only (reading your text, building scenes)")
    p.add_argument("--ctx", type=int, help="test this context size in tokens")
    p.add_argument("--out", help="folder for the report (default: playtests/reports)")
    p.add_argument("--seed", type=int, default=1, help="dice and model seed (default 1)")
    p.add_argument("--label", help="added to the report's file name, to keep a run after a change apart")
    p.add_argument("--no-gold", action="store_true", help="skip the gold set of player inputs")
    p.add_argument("--gold-only", action="store_true", help="only the gold set, no scenarios")

    a = ap.parse_args(argv)
    kinds = lambda s: [k.strip() for k in s.split(",")] if s else None

    if a.cmd == "playtest":
        from . import playtest
        _, failed = playtest.run(a.scenarios, a.quick, a.model, a.ctx, a.out, a.seed,
                                 play=not a.gold_only, gold=not a.no_gold, label=a.label, director=a.director)
        raise SystemExit(1 if failed else 0)
    elif a.cmd == "import-aid":
        importer.run(a.file, a.world)
    elif a.cmd == "migrate":
        migrate(a.old_dir)
    elif a.cmd == "worlds":
        for wid in world.list_worlds():
            meta, cards = world.load_world(wid)
            print(f"{wid}: {meta['title']} ({len(cards)} cards)")
    elif a.cmd == "refresh":
        save = db.Save(a.slot)
        meta = save.meta()
        new_meta, cards = world.load_world(meta["id"])
        save.refresh_from_pack(new_meta, cards)
        print(f"Slot {a.slot} now has {len(cards)} cards from the latest '{meta['id']}' pack (researched cards kept).")
    elif a.wcmd == "test":
        meta, _ = world.load_world(a.world)
        wk = wiki.wiki_for(meta, a.world)
        print(f"Wiki: {wk.base}")
        print("Search results for the page name:", wk.search(a.page, 5))
        page = wk.fetch(a.page)
        if not page:
            print(f"No page called '{a.page}'. Try another title.")
        else:
            print(f"Page: {page['title']} (revision {page['rev']}), {len(page['text'])} characters")
            print(page["text"][:600])
    elif a.wcmd == "sync":
        wiki.sync(a.world, kinds(a.kinds), a.limit, a.refetch)
    elif a.wcmd == "link":
        wiki.link(a.world, a.card, a.title)
    elif a.wcmd == "verify":
        wiki.verify(a.world, kinds(a.kinds), a.limit, a.only)
    elif a.wcmd == "review":
        wiki.review(a.world)
