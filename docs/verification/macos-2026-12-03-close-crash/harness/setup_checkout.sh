#!/usr/bin/env bash
# setup_checkout.sh <label> <python: 314|38> [hot_exit: true|false]
# A profile whose Packages/MarkdownGlance is the working checkout itself, so
# uncommitted changes are what runs, as the Linux skill's setup.sh does.
set -euo pipefail
S=/private/tmp/claude-501/-Users-liup-dev-MarkdownGlance/4f3f2d8b-476d-4210-a90a-556924eebc16/scratchpad
REPO=/Users/liup/dev/MarkdownGlance
LABEL=$1
PY=$2
HOT=${3:-false}
ROOT="$S/st/$LABEL"
DATA="$ROOT/home/Library/Application Support/Sublime Text"
if [ -e "$ROOT" ]; then echo "exists: $ROOT"; exit 1; fi
mkdir -p "$DATA/Packages/User" "$DATA/Lib/python$PY" "$DATA/Installed Packages"
ln -s "$REPO" "$DATA/Packages/MarkdownGlance"
ln -s "$REPO/.claude/skills/run-markdownglance/probe" "$DATA/Packages/MdglanceProbe"
if [ "$PY" = 314 ]; then
  cp -R "$S/st/head/home/Library/Application Support/Sublime Text/Lib/python314/." "$DATA/Lib/python314/"
else
  cp -R "$S/st/head4200/home/Library/Application Support/Sublime Text/Lib/python38/." "$DATA/Lib/python38/"
fi
printf '%s\n' '{' "    \"hot_exit\": $HOT," '    "update_check": false,' \
  '    "ignored_packages": ["Vintage"],' '    "index_files": false' '}' \
  | tee "$DATA/Packages/User/Preferences.sublime-settings" >/dev/null
echo '{}' | tee "$DATA/Packages/User/MarkdownGlance.sublime-settings" >/dev/null
echo "checkout $(git -C "$REPO" rev-parse --short HEAD) + working tree" | tee "$ROOT/commit"
