#!/usr/bin/env bash
# Isolated macOS Sublime Text profile running one commit of MarkdownGlance.
#   setup.sh <label> <commit>
# The package is what Package Control ships (git archive, export-ignore
# honoured) plus tests/ for the embedded suite, taken from a shared clone.
# Libraries are copied from the user's own Lib/python314: what Package
# Control installed on this Mac. Nothing outside the scratchpad is written.
set -euo pipefail
S=/private/tmp/claude-501/-Users-liup-dev-MarkdownGlance/4f3f2d8b-476d-4210-a90a-556924eebc16/scratchpad
REPO=/Users/liup/dev/MarkdownGlance
LABEL=$1
COMMIT=$2
SRC="$S/src/$LABEL/MarkdownGlance"
CLONE="$S/clones/$LABEL"
ROOT="$S/st/$LABEL"
H="$ROOT/home"
DATA="$H/Library/Application Support/Sublime Text"
USERLIB="$HOME/Library/Application Support/Sublime Text/Lib/python314"
if [ -e "$SRC" ]; then echo "exists: $SRC"; exit 1; fi
mkdir -p "$SRC" "$DATA/Packages/User" "$DATA/Lib/python314" "$DATA/Installed Packages"
git -C "$REPO" archive "$COMMIT" | tar -x -C "$SRC"
git clone -q --shared --no-checkout "$REPO" "$CLONE"
git -C "$CLONE" checkout -q "$COMMIT"
cp -R "$CLONE/tests" "$SRC/tests"
git -C "$REPO" rev-parse "$COMMIT" | tee "$ROOT/commit"
ln -s "$SRC" "$DATA/Packages/MarkdownGlance"
ln -s "$REPO/.claude/skills/run-markdownglance/probe" "$DATA/Packages/MdglanceProbe"
for d in markdown markdown-3.11.2.dist-info pymdownx pymdown_extensions-12.3.dist-info; do
  cp -R "$USERLIB/$d" "$DATA/Lib/python314/"
done
printf '%s\n' '{' '    "hot_exit": false,' '    "update_check": false,' \
  '    "ignored_packages": ["Vintage"],' '    "index_files": false' '}' \
  | tee "$DATA/Packages/User/Preferences.sublime-settings" >/dev/null
echo '{}' | tee "$DATA/Packages/User/MarkdownGlance.sublime-settings" >/dev/null
echo "ready: $LABEL at $ROOT"
