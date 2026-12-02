#!/usr/bin/env bash
# macOS port of run-markdownglance/drive.sh: one scenario, one isolated profile.
#   drive.sh <scenario> <label> [--keep]
# The instance runs the system Sublime Text binary with CFFIXED_USER_HOME
# pointing into the profile, so its data directory is the profile's, never
# ~/Library/Application Support/Sublime Text. A guard kills it at once if the
# plugin host reports any other data directory.
set -uo pipefail
S=/private/tmp/claude-501/-Users-liup-dev-MarkdownGlance/4f3f2d8b-476d-4210-a90a-556924eebc16/scratchpad
SKILL=/Users/liup/dev/MarkdownGlance/.claude/skills/run-markdownglance
MT="$S/mac/bin/mactool"
SCENARIO=$1
LABEL=$2
KEEP=0
[ "${3:-}" = "--keep" ] && KEEP=1
case "$SCENARIO" in
  */*|*.py) SCENARIO_FILE="$SCENARIO" ;;
  *) SCENARIO_FILE="$SKILL/scenarios/$SCENARIO.py" ;;
esac
[ -e "$SCENARIO_FILE" ] || { echo "no scenario $SCENARIO_FILE"; exit 2; }
ROOT="$S/st/$LABEL"
H="$ROOT/home"
AS="$H/Library/Application Support"
[ -d "$AS/Sublime Text/Packages/MarkdownGlance" ] || { echo "no profile $LABEL"; exit 2; }
NAME="$(basename "$SCENARIO_FILE" .py)"
EV="$ROOT/evidence/$NAME-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$EV"
PIDFILE="$ROOT/st.pid"
python3 -I - "$AS/probe.json" "$SCENARIO_FILE" "$EV" "$SKILL/fixtures" "$KEEP" <<'PY'
import json, sys
path, scenario, evidence, fixtures, keep = sys.argv[1:]
json.dump({"scenario": scenario, "evidence": evidence, "fixtures": fixtures,
           "keep_open": keep == "1"}, open(path, "w"), indent=2)
PY

# A subshell starts Sublime Text and waits for it, so its exit status lands in
# the evidence even after this script has returned (--keep, quit trials):
# 0 for a clean exit, 139 for SIGSEGV. macOS stops writing crash reports
# after enough of them, so the status is the evidence, not ~/Library/Logs.
: | tee "$PIDFILE" >/dev/null
(
  env CFFIXED_USER_HOME="$H" HOME="$H" PATH="$S/mac/shim:$PATH" \
    MDGLANCE_PIDFILE="$PIDFILE" MDGLANCE_SHIMLOG="$EV/shim.log" \
    "$S/${MDGLANCE_APP:-app}/Sublime Text.app/Contents/MacOS/sublime_text" --multiinstance >"$EV/console.log" 2>&1 &
  echo "$!" | tee "$PIDFILE" >/dev/null
  wait "$!"
  echo "$?" | tee "$EV/exit-status" >/dev/null
) </dev/null >/dev/null 2>&1 &
for _ in $(seq 1 40); do [ -s "$PIDFILE" ] && break; sleep 0.1; done
ST_PID=$(cat "$PIDFILE")
# Guard: the plugin host names the data directory; it must be the profile's.
for _ in $(seq 1 80); do
  HOST_LINE="$(pgrep -lf "plugin_host-3.(14|8) $ST_PID " || true)"
  [ -n "$HOST_LINE" ] && break
  sleep 0.25
done
case "$HOST_LINE" in
  *"${H#/private}/Library/Application Support/Sublime Text"*) ;;
  *) kill -9 "$ST_PID"; echo "GUARD: wrong or no data directory, killed: $HOST_LINE"; exit 3 ;;
esac
echo "sublime_text pid $ST_PID, evidence $EV"
# Same window as the Linux driver: 1700x1000, top left, below the menu bar.
for _ in $(seq 1 40); do
  "$MT" windows "$ST_PID" | grep -q . && break
  sleep 0.25
done
"$MT" resize "$ST_PID" 0 40 1700 1000 >/dev/null

window_id() { "$MT" windows "$ST_PID" | sort -k4,4nr | awk '$4 > 400 {print $1; exit}'; }

wait_for() { # wait_for <file> <seconds>
  local i=0
  while [ ! -e "$1" ]; do
    sleep 1; i=$((i + 1))
    [ -e "$1" ] && return 0
    [ "$i" -lt "$2" ] || { echo "timeout waiting for $(basename "$1")"; return 1; }
    kill -0 "$ST_PID" 2>/dev/null || { echo "sublime_text exited before $(basename "$1")"; return 1; }
  done
}

shoot() { # shoot <phase>
  local wid
  wid="$(window_id)"
  [ -n "$wid" ] || { echo "no window to shoot for $1"; return; }
  sleep 1.5
  screencapture -x -o -l "$wid" "$EV/$1.png" && echo "shot $1.png"
}

if wait_for "$EV/phases.json" 60; then
  [ "${MDGLANCE_ACTIVATE:-0}" = 1 ] && "$MT" activate "$ST_PID"
  while IFS=$'\t' read -r phase screenshot timeout; do
    if wait_for "$EV/$phase.done" "$((timeout + 30))"; then
      [ "$screenshot" = "True" ] && shoot "$phase"
    fi
    touch "$EV/go-$phase"
  done < <(python3 -I -c 'import json,sys
for p in json.load(open(sys.argv[1])): print(p["name"], p["screenshot"], p["timeout"], sep="\t")' "$EV/phases.json")
fi

if [ "$KEEP" = 1 ]; then
  echo "leaving sublime_text $ST_PID open"
else
  wait_for "$EV/exit.done" 30 || true
  for _ in $(seq 1 15); do kill -0 "$ST_PID" 2>/dev/null || break; sleep 1; done
  kill -0 "$ST_PID" 2>/dev/null && { echo "still running, terminating"; kill "$ST_PID"; }
  for _ in $(seq 1 20); do [ -s "$EV/exit-status" ] && break; sleep 0.25; done
  echo "sublime_text exit status $(cat "$EV/exit-status" 2>/dev/null)"
fi
mv "$AS/probe.json" "$EV/probe.json.used" 2>/dev/null
python3 -I "$SKILL/summarise.py" "$EV"
