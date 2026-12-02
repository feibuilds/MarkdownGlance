#!/usr/bin/env bash
# Every crash trial again, judged by Sublime Text's exit status (139 = SIGSEGV).
S=/private/tmp/claude-501/-Users-liup-dev-MarkdownGlance/4f3f2d8b-476d-4210-a90a-556924eebc16/scratchpad
SC=$S/mac/scenarios
Q="bash $S/mac/quit_trials.sh"
C="bash $S/mac/close_trials.sh"
echo "# Cmd+Q, preview open"
$Q fix 8
$Q v080 3
$Q fix 3 $SC/quit_layout_source_focus.py
$Q head 3 $SC/quit_layout_source_focus.py
for m in panel two full; do $Q fix 2 $SC/quit_layout_$m.py; $Q head 2 $SC/quit_layout_$m.py; done
echo "# Cmd+W on the last source"
for m in preview panel; do
  $C fix 4 $SC/close_last_$m.py
  $C head 3 $SC/close_last_$m.py
  $C v080 3 $SC/close_last_$m.py
done
echo "# build 4200"
MDGLANCE_APP=app4200 $Q fix4200 4
MDGLANCE_APP=app4200 $Q head4200 3
MDGLANCE_APP=app4200 $C fix4200 3 $SC/close_last_preview.py
MDGLANCE_APP=app4200 $C head4200 3 $SC/close_last_preview.py
echo "# minimal plugin, no package"
for m in none window source source_close source_layout deferred; do $Q bare 3 $SC/quit_$m.py; done
