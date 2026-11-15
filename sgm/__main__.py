import sys

TOOLS = {"import-aid", "worlds", "refresh", "wiki", "migrate", "playtest"}
HELP = """SGM: Saga GameMaster

  sgm                  start the game (full-screen app)
  sgm --plain          start the game in the plain terminal instead
  sgm worlds           list world packs
  sgm import-aid FILE --world ID   import an AI Dungeon story card export
  sgm wiki ...         wiki tools (test, sync, link, verify, review)
  sgm refresh SLOT     copy the latest cards into a save slot
  sgm migrate OLD_DIR  bring your card fixes and wiki downloads over from an older SGM folder
  sgm playtest         play the scripted scenarios against the real model and write a report
                       (sgm playtest --help for the options; --quick is a 2 minute run)
"""

args = sys.argv[1:]
if args and args[0] in TOOLS:
    from .cli import run
    run(args)
elif args and args[0] in ("-h", "--help", "help"):
    print(HELP)
elif args and args[0] == "--plain":
    from .main import main
    main()
else:
    try:
        from .tui import run
    except ImportError:
        print("The full-screen app needs the 'textual' package. Run `uv sync`, or use `--plain`.")
        sys.exit(1)
    run()
