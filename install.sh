#!/usr/bin/env bash
# Install the launcher, the menu entry and its icon. Idempotent: safe to run again after a pull.
#   ./install.sh                    install
#   ./install.sh --pin [after.desktop]  install, then pin it to the Cinnamon panel after that app
#                                       (default: after code.desktop)
#   ./install.sh --uninstall        remove the launcher, entry and icons (leaves your data alone)
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN="$HOME/.local/bin"
APPS="$HOME/.local/share/applications"
ICONS="$HOME/.local/share/icons/hicolor"

pin_to_panel() {
  # Cinnamon keeps the bottom panel's pinned apps in the window list applet's own settings file.
  # Backs the file up first; the applet watches it, so the icon appears without a restart in most cases.
  local cfg after
  after="${1:-}"
  cfg="$(ls "$HOME/.config/cinnamon/spices/grouped-window-list@cinnamon.org/"*.json 2>/dev/null | head -1)"
  if [ -z "$cfg" ]; then
    echo "  no Cinnamon window-list applet found; pin it by hand from the menu instead."
    return 0
  fi
  mkdir -p "$HOME/.local/state/ecp"
  cp "$cfg" "$HOME/.local/state/ecp/panel-backup-$(date +%Y%m%d-%H%M%S).json"
  python3 - "$cfg" "$after" <<'PYEOF'
import json, sys
path, after = sys.argv[1], sys.argv[2]
d = json.load(open(path))
apps = d["pinned-apps"]["value"]
if "ecp.desktop" in apps:
    apps.remove("ecp.desktop")
i = apps.index(after) + 1 if after and after in apps else len(apps)
apps.insert(i, "ecp.desktop")
d["pinned-apps"]["value"] = apps
json.dump(d, open(path, "w"), indent=4)
print("  pinned:", " ".join(apps))
PYEOF
  echo "  a backup of the panel config is in ~/.local/state/ecp/"
}

uninstall() {
  rm -f "$BIN/ecp-launch" "$BIN/ecp" "$APPS/ecp.desktop" "$ICONS/scalable/apps/ecp.svg"
  for s in 512 256 128 64 48 32 24 16; do rm -f "$ICONS/${s}x${s}/apps/ecp.png"; done
  command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APPS" 2>/dev/null || true
  command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -f -t "$ICONS" 2>/dev/null || true
  echo "Removed. Your store at ~/.local/share/ecp and config at ~/.config/ecp are untouched."
  exit 0
}
[ "${1:-}" = "--uninstall" ] && uninstall
PIN=""
case "${1:-}" in
  --pin) PIN="${2:-code.desktop}" ;;
esac

command -v uv >/dev/null 2>&1 || { echo "uv is required: https://docs.astral.sh/uv/" >&2; exit 1; }

echo "Syncing dependencies"
( cd "$REPO" && uv sync --extra dev >/dev/null )

echo "Linking commands into $BIN"
mkdir -p "$BIN"
ln -sfn "$REPO/bin/ecp-launch" "$BIN/ecp-launch"
ln -sfn "$REPO/bin/ecp-cli" "$BIN/ecp"

echo "Installing the icon"
mkdir -p "$ICONS/scalable/apps"
cp "$REPO/desktop/ecp.svg" "$ICONS/scalable/apps/ecp.svg"
# PNG sizes are rendered ahead of time and shipped in the repo, so installing needs no converter.
for f in "$REPO"/desktop/icons/ecp-*.png; do
  s="$(basename "$f" .png)"; s="${s#ecp-}"
  mkdir -p "$ICONS/${s}x${s}/apps"
  cp "$f" "$ICONS/${s}x${s}/apps/ecp.png"
done

echo "Installing the menu entry"
mkdir -p "$APPS"
cp "$REPO/desktop/ecp.desktop" "$APPS/ecp.desktop"
chmod +x "$APPS/ecp.desktop"

command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APPS" 2>/dev/null || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -f -t "$ICONS" 2>/dev/null || true

if [ ! -f "${ECP_CONFIG:-$HOME/.config/ecp/config.toml}" ]; then
  echo "Creating the config and store"
  ( cd "$REPO" && uv run ecp init )
fi

case ":$PATH:" in
  *":$BIN:"*) ;;
  *) echo "  note: $BIN is not on your PATH. Add it to use the ecp command from a shell." ;;
esac

if [ -n "$PIN" ]; then
  echo "Pinning to the panel after $PIN"
  pin_to_panel "$PIN"
fi

cat <<EOF

Installed.
  Menu:  Engineering Control Plane (or ./install.sh --pin to put it on the panel)
  Shell: ecp ui · ecp inbox · ecp --help
  Data:  ~/.local/share/ecp/ecp.sqlite   Config: ~/.config/ecp/config.toml
EOF
