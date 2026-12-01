#!/bin/bash
# Installs the Elevate Mines render agent on this Mac (run from the repo: bash mac-agent/install.sh)
set -e
REPO="$(cd "$(dirname "$0")/.." && pwd)"
command -v ffmpeg >/dev/null || { echo "Installing ffmpeg (Homebrew)"; brew install ffmpeg; }
mkdir -p "$REPO/render/assets"
[ -f "$REPO/render/assets/Montserrat.ttf" ] || curl -sL -o "$REPO/render/assets/Montserrat.ttf" "https://github.com/google/fonts/raw/main/ofl/montserrat/Montserrat%5Bwght%5D.ttf"
python3 -m venv "$REPO/.venv-agent"
"$REPO/.venv-agent/bin/pip" install -q --upgrade pip
"$REPO/.venv-agent/bin/pip" install -q -r "$REPO/render/requirements.txt"
[ -f ~/.elevate-agent.env ] || cp "$REPO/mac-agent/elevate-agent.env.example" ~/.elevate-agent.env
mkdir -p ~/ElevateMines/render-inbox ~/ElevateMines/render-out ~/Library/Logs
PLIST=~/Library/LaunchAgents/com.elevatemines.render-agent.plist
sed -e "s#__PY__#$REPO/.venv-agent/bin/python#" -e "s#__AGENT__#$REPO/mac-agent/agent.py#" -e "s#__HOME__#$HOME#g" \
  "$REPO/mac-agent/com.elevatemines.render-agent.plist" > "$PLIST"
launchctl unload "$PLIST" 2>/dev/null || true
launchctl load "$PLIST"
echo "Agent installed. Edit ~/.elevate-agent.env, then: launchctl kickstart -k gui/$(id -u)/com.elevatemines.render-agent"
echo "Log: ~/Library/Logs/elevate-render-agent.log"
