#!/usr/bin/env bash
# Run scenarios in a real Sublime Text on a macOS CI runner.
#
#   MDGLANCE_ST_BUILD=4200 .claude/skills/run-markdownglance/macos.sh <scenario>...
#
# macOS has no portable Sublime Text: the app keeps its packages, libraries and
# settings in ~/Library/Application Support/Sublime Text, the user's own
# profile, and this script replaces that directory. So it runs only where
# CI=true, on a runner that is thrown away afterwards; on a Mac of your own,
# use the app by hand. It does what setup.sh and drive.sh do on Linux, with the
# same probe, scenarios and summary. A screenshot is of the whole screen.
# Real keys go through System Events and the wheel through CoreGraphics, from
# the probe inside Sublime Text, which the runner allows only because the app
# is started straight from this shell: macOS asks the process responsible for
# a launch, and `open` would make Sublime Text its own, with no permissions.
#
# The build is 4215 unless MDGLANCE_ST_BUILD says otherwise. Evidence lands in
# $RUNNER_TEMP/mdglance-st/evidence/<scenario>/. The exit code is 0 only when
# every scenario passed.
set -uo pipefail

SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$SKILL_DIR/../../.." && pwd)"
BUILD="${MDGLANCE_ST_BUILD:-4215}"
WORK="${RUNNER_TEMP:-/tmp}/mdglance-st"
APP="$WORK/Sublime Text.app"
DATA="$HOME/Library/Application Support/Sublime Text"
# The probe reads probe.json beside the directory that holds Packages, which
# on Linux is the portable root and here is Application Support.
CONTROL="$(dirname "$DATA")/probe.json"

[ "$(uname -s)" = Darwin ] || { echo "macOS only; on Linux use setup.sh and drive.sh"; exit 2; }
[ "${CI:-}" = true ] || { echo "refusing: this replaces $DATA, so it runs only in CI"; exit 2; }
[ $# -gt 0 ] || { echo "usage: macos.sh <scenario>..."; exit 2; }

if [ "$BUILD" -ge 4205 ]; then
  PYTHON=3.14
  LIBRARIES=("Markdown==3.11" "pymdown-extensions==12.1")
else
  PYTHON=3.8
  LIBRARIES=("Markdown==3.2.2" "pymdown-extensions==8.1.1")
fi

mkdir -p "$WORK"
if [ ! -d "$APP" ]; then
  echo "downloading build $BUILD"
  curl -fsSL -o "$WORK/st.zip" "https://download.sublimetext.com/sublime_text_build_${BUILD}_mac.zip"
  # ditto, not unzip: the archive carries AppleDouble entries for the bundle.
  ditto -x -k "$WORK/st.zip" "$WORK"
fi

# The same profile setup.sh builds, copied rather than linked: the probe finds
# probe.json from its own path, and a copy keeps that path plain.
rm -rf "$DATA"
LIB="$DATA/Lib/python${PYTHON/./}"
mkdir -p "$DATA/Packages/User" "$DATA/Installed Packages" "$LIB"
rsync -a --exclude .git "$REPO/" "$DATA/Packages/MarkdownGlance/"
ditto "$SKILL_DIR/probe" "$DATA/Packages/MdglanceProbe"
python3 -m pip install --quiet --disable-pip-version-check \
  --target "$LIB" --python-version "$PYTHON" --only-binary=:all: --no-deps \
  --ignore-requires-python "${LIBRARIES[@]}"
cat >"$DATA/Packages/User/Preferences.sublime-settings" <<'EOF'
{
    "hot_exit": false,
    "update_check": false,
    "ignored_packages": ["Vintage"],
    "index_files": false
}
EOF
echo '{}' >"$DATA/Packages/User/MarkdownGlance.sublime-settings"
echo "Sublime Text $BUILD (Python $PYTHON) with $(ls "$LIB" | tr '\n' ' ')"

wait_for() { # wait_for <file> <seconds> <pid>
  local i=0
  while [ ! -e "$1" ]; do
    sleep 1; i=$((i + 1))
    [ -e "$1" ] && return 0
    [ "$i" -lt "$2" ] || { echo "timeout waiting for $(basename "$1")"; return 1; }
    kill -0 "$3" 2>/dev/null || { echo "Sublime Text exited before $(basename "$1")"; return 1; }
  done
}

shoot() { # shoot <png>: the whole screen; give up rather than hang on a prompt
  # What wmctrl does on Linux: in front, and as large as the screen allows
  # above the Dock. The runner's screen is 1024x768.
  osascript -e 'tell application "System Events"
    tell (first process whose bundle identifier starts with "com.sublimetext")
      set frontmost to true
      set position of window 1 to {0, 30}
      set size of window 1 to {1024, 660}
    end tell
  end tell' >/dev/null 2>&1 || echo "could not place the window"
  sleep 1.5
  screencapture -x "$1" >/dev/null 2>&1 &
  local pid=$! i
  for i in $(seq 1 10); do kill -0 "$pid" 2>/dev/null || break; sleep 1; done
  if kill -0 "$pid" 2>/dev/null; then
    kill "$pid"; echo "screencapture hung for $(basename "$1")"
  else
    echo "shot $(basename "$1")"
  fi
}

run_one() { # run_one <scenario>
  local file="$SKILL_DIR/scenarios/$1.py" ev="$WORK/evidence/$1" pid phase screenshot timeout
  [ -e "$file" ] || { echo "no scenario $file"; return 1; }
  rm -rf "$ev"; mkdir -p "$ev"
  python3 - "$CONTROL" "$file" "$ev" "$SKILL_DIR/fixtures" <<'EOF'
import json, sys
path, scenario, evidence, fixtures = sys.argv[1:]
json.dump({"scenario": scenario, "evidence": evidence, "fixtures": fixtures,
           "keep_open": False}, open(path, "w"), indent=2)
EOF
  "$APP/Contents/MacOS/sublime_text" >"$ev/console.log" 2>&1 &
  pid=$!
  if wait_for "$ev/phases.json" 60 "$pid"; then
    while IFS=$'\t' read -r phase screenshot timeout; do
      if wait_for "$ev/$phase.done" "$((timeout + 30))" "$pid"; then
        [ "$screenshot" = "True" ] && shoot "$ev/$phase.png"
      fi
      touch "$ev/go-$phase"
    done < <(python3 -c 'import json,sys
for p in json.load(open(sys.argv[1])): print(p["name"], p["screenshot"], p["timeout"], sep="\t")' "$ev/phases.json")
  else
    shoot "$ev/no-probe.png"
  fi
  wait_for "$ev/exit.done" 30 "$pid" || true
  for _ in $(seq 1 15); do kill -0 "$pid" 2>/dev/null || break; sleep 1; done
  if kill -0 "$pid" 2>/dev/null; then
    echo "still running, terminating"
    kill "$pid"
    wait "$pid" 2>/dev/null
  fi
  rm -f "$CONTROL"
  python3 "$SKILL_DIR/summarise.py" "$ev"
}

mkdir -p "$WORK/evidence"
status=0
for scenario in "$@"; do
  echo "== $scenario"
  log="$WORK/evidence/$scenario.txt"
  run_one "$scenario" 2>&1 | tee "$log"
  [ "${PIPESTATUS[0]}" = 0 ] || status=1
  if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
    printf '### %s on build %s\n\n```text\n%s\n```\n\n' "$scenario" "$BUILD" "$(cat "$log")" >>"$GITHUB_STEP_SUMMARY"
  fi
done
exit "$status"
