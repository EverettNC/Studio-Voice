#!/bin/sh
set -eu
PLIST="$HOME/Library/LaunchAgents/com.christmanai.studio-voice.plist"
launchctl unload "$PLIST" 2>/dev/null || true
rm -f "$PLIST"
echo "Studio Voice LaunchAgent removed."
