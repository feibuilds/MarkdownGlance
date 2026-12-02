#!/usr/bin/env bash
# quit_trials.sh <label> <n> [scenario]: set a layout up (scenario), quit with a
# real Cmd+Q posted to the test instance, and report Sublime Text's exit status.
S=/private/tmp/claude-501/-Users-liup-dev-MarkdownGlance/4f3f2d8b-476d-4210-a90a-556924eebc16/scratchpad
LABEL=$1
N=$2
SCENARIO=${3:-preview}
for i in $(seq 1 "$N"); do
  OUT=$(bash "$S/mac/drive.sh" "$SCENARIO" "$LABEL" --keep 2>&1)
  SETUP=$(echo "$OUT" | grep -E '^RESULT' | cut -c1-12)
  EV=$(echo "$OUT" | grep -E '^RESULT' | sed 's/.* - //')
  PID=$(cat "$S/st/$LABEL/st.pid")
  sleep 1
  "$S/mac/bin/mactool" key "$PID" cmd+q
  for _ in $(seq 1 60); do [ -s "$EV/exit-status" ] && break; sleep 0.5; done
  ST=$(cat "$EV/exit-status" 2>/dev/null)
  if [ -z "$ST" ]; then kill -9 "$PID"; C="HUNG, killed"; else
    case "$ST" in 0) C=clean ;; 139) C="CRASH (SIGSEGV)" ;; *) C="exit $ST" ;; esac
  fi
  echo "$LABEL $(basename "$SCENARIO") trial $i pid $PID [setup $SETUP]: $C"
done
