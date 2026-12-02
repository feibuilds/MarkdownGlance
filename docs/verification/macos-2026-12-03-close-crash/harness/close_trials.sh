#!/usr/bin/env bash
# close_trials.sh <label> <n> <scenario>: run it to the end; CRASH when macOS wrote a report for the pid.
S=/private/tmp/claude-501/-Users-liup-dev-MarkdownGlance/4f3f2d8b-476d-4210-a90a-556924eebc16/scratchpad
for i in $(seq 1 "$2"); do
  OUT=$(bash "$S/mac/drive.sh" "$3" "$1" 2>&1)
  RES=$(echo "$OUT" | grep -E '^RESULT' | cut -c1-12)
  ST=$(echo "$OUT" | grep -E '^sublime_text exit status' | awk '{print $4}')
  PID=$(cat "$S/st/$1/st.pid")
  case "$ST" in 0) C=clean ;; 139) C="CRASH (SIGSEGV)" ;; *) C="exit $ST" ;; esac
  echo "$1 $(basename "$3") trial $i pid $PID [$RES]: $C"
done
