#!/usr/bin/env bash
# quit_trials.sh <label> <n> [scenario]: open a preview (scenario), quit with a
# real Cmd+Q, record whether macOS wrote a crash report for that pid.
S=/private/tmp/claude-501/-Users-liup-dev-MarkdownGlance/4f3f2d8b-476d-4210-a90a-556924eebc16/scratchpad
LABEL=$1
N=$2
SCENARIO=${3:-preview}
for i in $(seq 1 "$N"); do
  bash "$S/mac/drive.sh" "$SCENARIO" "$LABEL" --keep >/dev/null 2>&1
  PID=$(cat "$S/st/$LABEL/st.pid")
  sleep 1
  "$S/mac/bin/mactool" key "$PID" cmd+q
  for _ in $(seq 1 30); do kill -0 "$PID" 2>/dev/null || break; sleep 0.5; done
  if kill -0 "$PID" 2>/dev/null; then kill -9 "$PID"; echo "$LABEL $SCENARIO trial $i pid $PID: HUNG, killed"; continue; fi
  sleep 6
  if grep -l "\"pid\" : $PID," ~/Library/Logs/DiagnosticReports/sublime_text-*.ips >/dev/null 2>&1; then
    echo "$LABEL $SCENARIO trial $i pid $PID: CRASH"
  else
    echo "$LABEL $SCENARIO trial $i pid $PID: clean"
  fi
done
