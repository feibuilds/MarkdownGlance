#!/usr/bin/env bash
# matrix.sh <label> <scenario>...: run each scenario once, keep each summary.
S=/private/tmp/claude-501/-Users-liup-dev-MarkdownGlance/4f3f2d8b-476d-4210-a90a-556924eebc16/scratchpad
LABEL=$1
shift
OUT="$S/results/$LABEL"
mkdir -p "$OUT"
for SC in "$@"; do
  case "$SC" in
    embedded_suite|symlink_links) FILE="$S/mac/scenarios/$SC.py" ;;
    close_source) FILE="/Users/liup/dev/MarkdownGlance/.claude/skills/run-markdownglance/scenarios/close_source.py" ;;
    *) FILE="$SC" ;;
  esac
  NAME="$(basename "$SC" .py)"
  START=$(date +%s)
  bash "$S/mac/drive.sh" "$FILE" "$LABEL" 2>&1 | grep -v "Segmentation fault" | tee "$OUT/$NAME.txt" >/dev/null
  echo "$LABEL $NAME $(( $(date +%s) - START ))s $(grep -E '^RESULT' "$OUT/$NAME.txt" | cut -c1-12) exit=$(grep -E '^sublime_text exit status' "$OUT/$NAME.txt" | awk '{print $4}')"
done
