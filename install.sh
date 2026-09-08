#!/usr/bin/env bash
# Install the launcher, the menu entry and its icon. Idempotent: safe to run again after a pull.
#   ./install.sh            install
#   ./install.sh --uninstall  remove the launcher, entry and icons (leaves your data alone)
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN="$HOME/.local/bin"
APPS="$HOME/.local/share/applications"
ICONS="$HOME/.local/share/icons/hicolor"

uninstall() {
  rm -f "$BIN/ecp-launch" "$BIN/ecp" "$APPS/ecp.desktop" "$ICONS/scalable/apps/ecp.svg"
  for s in 512 256 128 64 48 32 24 16; do rm -f "$ICONS/${s}x${s}/apps/ecp.png"; done
  command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APPS" 2>/dev/null || true
  command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -f -t "$ICONS" 2>/dev/null || true
  echo "Removed. Your store at ~/.local/share/ecp and config at ~/.config/ecp are untouched."
  exit 0
}
[ "${1:-}" = "--uninstall" ] && uninstall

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

cat <<EOF

Installed.
  Menu:  Engineering Control Plane (right-click the entry to pin it to the panel)
  Shell: ecp ui · ecp inbox · ecp --help
  Data:  ~/.local/share/ecp/ecp.sqlite   Config: ~/.config/ecp/config.toml
EOF
