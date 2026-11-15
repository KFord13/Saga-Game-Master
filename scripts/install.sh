#!/usr/bin/env bash
# Installs the `sgm` command and an app-launcher entry. Safe to run again.
set -e
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BIN="$HOME/.local/bin"
CONF="$HOME/.config/sgm"
APPS="$HOME/.local/share/applications"
mkdir -p "$BIN" "$CONF" "$APPS"

if [ ! -f "$CONF/env" ]; then
cat > "$CONF/env" << 'ENVEOF'
# SGM settings, loaded every time you start `sgm`. Edit freely.
export SGM_MODEL="hf.co/LatitudeGames/Wayfarer-12B-GGUF:Q3_K_M"
# export SGM_NUM_CTX=12288    # context in tokens (default 12288; use 8192 if turns get slow)
# export SGM_AUDIT=rules      # rules (default) | strict | names | off
# export SGM_DEBUG=1          # write ~/.local/share/sgm/debug.jsonl
# export SGM_TYPEWRITER=off   # show the story instantly instead of typing it out
# export SGM_MOUSE=off        # off lets your terminal select text normally
# export SGM_THEME=classic    # SGM's own colors instead of following your Omarchy theme
ENVEOF
echo "Created $CONF/env (edit it to change the model or other settings)."
fi

cat > "$BIN/sgm" << LAUNCHEOF
#!/usr/bin/env bash
[ -f "\$HOME/.config/sgm/env" ] && . "\$HOME/.config/sgm/env"
cd "$HERE" && exec uv run python -m sgm "\$@"
LAUNCHEOF
chmod +x "$BIN/sgm"

if command -v xdg-terminal-exec >/dev/null; then
  EXEC="xdg-terminal-exec --app-id=TUI.tile -e $BIN/sgm"; TERM_FLAG=false   # how Omarchy launches terminal apps
else
  EXEC="$BIN/sgm"; TERM_FLAG=true
fi
cat > "$APPS/sgm.desktop" << DESKEOF
[Desktop Entry]
Version=1.0
Type=Application
Name=Saga GameMaster
Comment=Local AI text adventure
Exec=$EXEC
Terminal=$TERM_FLAG
Categories=Game;
StartupNotify=true
DESKEOF

echo "Installed: $BIN/sgm (points at $HERE) and the launcher entry $APPS/sgm.desktop"
case ":$PATH:" in
  *":$BIN:"*) echo "Type  sgm  in any terminal to play." ;;
  *) echo "NOTE: $BIN is not on your PATH. Add it, or run $BIN/sgm directly." ;;
esac
command -v uv >/dev/null || echo "NOTE: 'uv' was not found on your PATH; sgm needs it."
echo "For the bigger context to stay fast, run once:  bash scripts/ollama-tune.sh"
