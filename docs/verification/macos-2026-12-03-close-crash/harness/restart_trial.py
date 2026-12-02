"""restart_trial.py <label> <n>: quit with a preview open, then start again.

Run 1 opens preview.md with its preview and quits with a real Cmd+Q. The
session Sublime wrote is read back: the window's layout and the package's
`mdglance.window` record. Run 2 starts the same profile and runs
restore_check.py, which waits for the preview ADR 0018 promises. Each trial
starts from no session at all.
"""
import glob
import json
import os
import subprocess
import sys
import time

S = "/private/tmp/claude-501/-Users-liup-dev-MarkdownGlance/4f3f2d8b-476d-4210-a90a-556924eebc16/scratchpad"
MT = S + "/mac/bin/mactool"
label, n = sys.argv[1], int(sys.argv[2])
data = "{}/st/{}/home/Library/Application Support/Sublime Text".format(S, label)
local = data + "/Local"


def crashed(pid):
    time.sleep(6)
    for path in glob.glob(os.path.expanduser("~/Library/Logs/DiagnosticReports/sublime_text-*.ips")):
        if '"pid" : {},'.format(pid) in open(path).read():
            return True
    return False


def session():
    for name in ("Session.sublime_session", "Auto Save Session.sublime_session"):
        path = os.path.join(local, name)
        if os.path.exists(path):
            windows = json.load(open(path)).get("windows", [])
            if windows:
                w = windows[0]
                return name, {
                    "cells": len(w.get("layout", {}).get("cells", [])),
                    "record": w.get("settings", {}).get("mdglance.window"),
                }
    return None, None


for trial in range(1, n + 1):
    for name in glob.glob(local + "/*.sublime_session"):
        os.remove(name)
    out = subprocess.run(["bash", S + "/mac/drive.sh", "preview", label, "--keep"],
                         capture_output=True, text=True).stdout
    setup = [l for l in out.splitlines() if l.startswith("RESULT")]
    pid = open("{}/st/{}/st.pid".format(S, label)).read().strip()
    time.sleep(1)
    subprocess.run([MT, "key", pid, "cmd+q"])
    for _ in range(30):
        if subprocess.run(["kill", "-0", pid], capture_output=True).returncode:
            break
        time.sleep(0.5)
    run1 = "CRASH" if crashed(pid) else "clean"
    which, saved = session()
    out = subprocess.run(["bash", S + "/mac/drive.sh", S + "/mac/scenarios/restore_check.py", label],
                         capture_output=True, text=True).stdout
    evidence = [l for l in out.splitlines() if l.startswith("RESULT")][-1].split(" - ")[-1]
    state = json.load(open(evidence + "/restore-state.json"))
    checks = json.load(open(evidence + "/restored.json"))["checks"]
    print(json.dumps({
        "label": label, "trial": trial, "setup": setup[0][:12] if setup else None,
        "quit": run1, "session_file": which, "saved": saved,
        "restart": {k: state[k] for k in ("groups", "empty_groups", "surface", "document")},
        "checks": checks,
    }))
