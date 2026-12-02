# macOS, 2026-12-03: closing a source crashed Sublime Text, and the fix

## 中文摘要

- **缺陷（0.8.0 起就有）：** 在 macOS 上，预览打开时关闭窗口里最后一个 Markdown 文件，Sublime Text 会崩溃（`group_data_source::pre_close`，`0x40` 空指针）。用 Cmd+W 关闭时，4215 上 HEAD 和 0.8.0 共 12/12 崩溃，4200 上 3 次崩 1 次；在 `hot_exit` 关闭时用 Cmd+Q 退出，也几乎每次都崩。见 [Measurements](#measurements)。
- **原因：** Sublime 在移除 sheet 的过程中调用 `on_pre_close`，包在里面同步收回预览的分组。不装包的最小插件只要在 `on_pre_close` 里改布局就 3/3 崩溃；只关视图、或者推迟到 `set_timeout`，都是 0/3。见 [Cause](#cause)。
- **修复：** 源文件的 `on_pre_close` 只记下 window 和 buffer id，关闭和收回分组推迟一个 tick 执行（`preview/adapter/events.py`）。`UseCases.source_closed` / `PanelController.source_closed` 改为接收 `(window, buffer_id)`。见 [Fix](#fix)。
- **结果：** 修复版共 32 次 Cmd+Q / Cmd+W 试验全部正常退出；提交后的 `close_source` 另在 macOS CI 的两个 build 上通过；全部 scenario 结束时退出状态都是 0；新增的 `close_source` 在两个 build 上都通过；`hot_exit` 打开时重启后预览照常恢复。见 [Regression](#regression)。
- **补跑：** 运行中途锁屏，导致 8 个依赖焦点或按键的 scenario 失败；解锁后全部重跑通过。其中 `keyboard_scroll` 还需要切到 US 键盘布局，因为拼音输入法会拦截按键，HEAD 在拼音模式下也以同样方式失败。见 [Reruns](#reruns)。
- **更正：** [macos-2026-12-03.md](macos-2026-12-03.md) 里依据 macOS 崩溃报告得出的次数有漏记，本记录改用进程退出状态。

## Revisions and environment

| | |
| --- | --- |
| Before | `fae0c4d` (0.8.0) and `665d032` (HEAD) |
| Fix | `ef9ac00`, committed on `0286c31`. Tested as the same change on `665d032`, uncommitted; the five commits between them touch no package file. Only `close_source` differs from what ran here: it now presses its key through the probe's `send`, new in `0286c31`, where the runs below used xdotool; the committed form passed in CI (see [Limits](#limits)) |
| Host | macOS 27.0.1 (26A434), arm64; Sublime Text 4215 (Python 3.14.6) and 4200 (Python 3.8.12) |

The harness is the one in [macos-2026-12-03](macos-2026-12-03/harness), with
one change that matters: **a crash is now the process's exit status** (139
SIGSEGV, 138 SIGBUS), recorded by a subshell that waits for Sublime Text, in
[harness/drive.sh](macos-2026-12-03-close-crash/harness/drive.sh). macOS
stops writing crash reports to `~/Library/Logs/DiagnosticReports` after a run
of them, so the first record's counts, which read those reports, missed
crashes. The fix profiles link the checkout itself, as the Linux skill does.

## Measurements

Every trial, in order, is in
[trials.txt](macos-2026-12-03-close-crash/trials.txt).

| Build 4215 | 0.8.0 | HEAD | Fix |
| --- | --- | --- | --- |
| Close key on the last Markdown file, preview open | 3 of 3 crashed | 3 of 3 | 0 of 4 |
| The same, preview and contents panel open | 3 of 3 | 3 of 3 | 0 of 4 |
| Cmd+Q, preview open, `hot_exit` off | 3 of 3 | 5 of 7 | 0 of 8 |
| Cmd+Q, focus on the source | | 3 of 3 (one SIGBUS) | 0 of 3 |
| Cmd+Q, preview and panel / two documents | | 4 of 4 | 0 of 4 |
| Cmd+Q, full-screen preview (no group of its own) | | 0 of 2 | 0 of 2 |

| Build 4200 | HEAD | Fix |
| --- | --- | --- |
| Close key on the last Markdown file, preview open | 1 of 3 | 0 of 3 |
| Cmd+Q, preview open, `hot_exit` off | 0 of 3 | 0 of 4 |

With `hot_exit` on, Sublime's default, Cmd+Q did not crash HEAD (3 of 3
clean, [restart.txt](macos-2026-12-03-close-crash/restart.txt)): the window's
`on_pre_close_window` then comes before any `on_pre_close`
([quit-order-hot-exit-on.log](macos-2026-12-03-close-crash/quit-order-hot-exit-on.log)),
so every session is closed with `restore=False` and no group is taken out.
With it off the order is the other way round
([quit-order-hot-exit-off.log](macos-2026-12-03-close-crash/quit-order-hot-exit-off.log)).
The close key needs no such setting: it crashes on the default configuration.

The faulting thread is the same in every report; [stacks.txt](macos-2026-12-03-close-crash/stacks.txt)
has the close-key one, which ends in `edit_window::close_file`, and the quit one.

## Cause

`SourceAndSurfaceListener.on_pre_close` ran `PanelController.source_closed`
and `UseCases.source_closed` on the spot. For the last Markdown file in a
window that closes the session with `SOURCE_CLOSED`, `_reshow` finds nothing
to show and `close_stage(restore=True)` closes the preview and calls
`LayoutOwner._collapse`, a `set_layout`, while Sublime Text is in the middle
of removing the source's sheet. Sublime then dereferences the group it was
removing from.

The minimal plugin with no MarkdownGlance installed
([QuitRepro](macos-2026-12-03-close-crash/harness/QuitRepro/quit_repro.py),
Cmd+Q with `hot_exit` off) isolates it:

| The source's `on_pre_close`… | Crashed |
| --- | --- |
| does nothing | 0 of 3 |
| (`on_pre_close_window` closes the preview view) | 0 of 3 |
| closes the preview view | 0 of 3 |
| drops the second group | **3 of 3** |
| closes the preview and drops its group | **3 of 3** |
| does both through `sublime.set_timeout(..., 0)` | 0 of 3 |

The correction to the first record: taking the group out is enough on its
own; it was not the pair of steps.

ADR 0001's Phase 0, measured on Linux only, recorded that "the following UI
callback restored the original 1×1 layout" after a tab close; the restore
had since moved into `on_pre_close` itself.

## Fix

- `preview/adapter/events.py`: the source branch of `on_pre_close` keeps the
  window and the buffer id and runs the close through `_ui`, as the surface
  branch already did. The comment there says why.
- `PanelController.source_closed(window, buffer_id)` and
  `UseCases.source_closed(window, buffer_id)`: they run after the view is
  gone, so they no longer ask it for anything.
- `tests/state`: the five calls take the new arguments, and the source is
  taken out of the fake window first, which is the order the adapter now
  reports in.
- `.claude/skills/run-markdownglance/scenarios/close_source.py`: the close key
  on a source; the other document takes the stage, then the last one takes
  preview and panel away and the window is back to one group, with nothing
  raised on the plugin host's stderr (checked by a canary exception).

A tick between the close and the clean-up is safe: `on_activated` and the
close command's reconcile are queued after it, and reconcile only sweeps
surfaces, never sessions.

## Regression

| | Fix, 4215 | Fix, 4200 |
| --- | --- | --- |
| Host CPython 3.9.6, Markdown 3.2.2 | 567 run, all pass (2 skipped) | |
| Embedded suite | 567 run, 9 environmental failures (a) | the same 9 (a) |
| close_source | pass | pass |
| preview, tasklist, preview_scheme, symlink_links, highlight, supsub, panel_toggle, render_failure | pass | pass |
| goto_anything, follow_focus, panel_navigation, preview_switch, keyboard_scroll, zoom_reach | pass (c) | pass (c) |
| svg_render, stale_libraries | pass | not run |
| math | fail, codecogs (b) | not run |
| Exit status at the end of every scenario | 0 | 0 |

(a) The seven `test_phantom_view` and two `test_mermaid_local` cases that
need the pure suite's stubs; see the first record. `test_package_identity`
passes here because the checkout has `docs/`.

(b) As in the first record: codecogs draws the invalid formula.

(c) After the reruns below. [summary.json](macos-2026-12-03-close-crash/summary.json)
holds the last run of every cell with its exit status, and `runs/` its JSON.

On HEAD, by contrast, Sublime Text often ended a scenario with SIGSEGV: the
probe's closing `exit` takes the same path as a quit with `hot_exit` off.

Restart, ADR 0018: with `hot_exit` on, a quit with a preview open and a second
start bring the preview back in its pane, on the fix as on HEAD (3 of 3
each). With it off Sublime reopens no files; the second start is one empty
group, with no pane left behind.

## Reruns

The screen locked at about 11:34 during the regression run. From then on
the test instance was not the active application: posted keys were dropped and `focus_view` raised no
`on_activated`. HEAD failed the same three focus scenarios under the lock
([locked](macos-2026-12-03-close-crash/locked)), and `panel_navigation` and
`follow_focus` passed on the fix once the screen was unlocked again.

Rerun unlocked, the five on 4200 (`goto_anything`, `follow_focus`,
`preview_switch`, `panel_navigation`, `zoom_reach`) and `zoom_reach` and
`preview_switch` on 4215 pass. `preview_switch` was run on HEAD alongside: it
passes there too, and Sublime Text then ends with SIGSEGV (139), this defect.

`keyboard_scroll` failed on the fix and on HEAD alike on two checks, Ctrl+K, V
and Down in the source, and the instance would not exit: the selected input
source had become a pinyin input method, which took the posted `v` into a
composition, dirtied the buffer, and left a save prompt at the exit. With the
US layout selected for the run, and the user's input method put back after it
([inputsource.swift](macos-2026-12-03-close-crash/harness/inputsource.swift)),
it passes on the fix with exit status 0.

## Limits

- The committed `close_source` presses Ctrl+W, Cmd+W on macOS, with the
  probe's `send`, which `0286c31` added after these runs. That form was not
  run on this machine: on macOS `send` presses keys in the first process
  whose bundle identifier starts with `com.sublimetext`, which here can be
  the user's own Sublime Text. It ran instead in the **Sublime Text on
  macOS** workflow, [run 46997061473](https://github.com/feibuilds/MarkdownGlance/actions/runs/46997061473)
  on `8048f0a`, one Sublime Text on the runner: every check passes on 4200
  and on 4215, the canary is seen and nothing else is raised
  ([ci-46997061473](macos-2026-12-03-close-crash/ci-46997061473)). Its
  `macos.sh` does not read Sublime Text's exit status, so the probe's final
  `exit` is not covered there; the close itself is, since `close-alpha` is
  checked after it.
- macOS only. Linux and Windows take the same code path, but whether they
  crashed was not measured; the Linux driver does not read Sublime Text's exit
  status.
- Clones (one buffer in two views) behave as before: closing one ends the
  session. Not changed and not tested here.
