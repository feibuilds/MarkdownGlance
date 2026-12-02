from mdglance_probe import phase
def go(ctx): ctx.window.run_command('quit_repro', {'mode': 'trace'})
PHASES = [phase('built', action=go, screenshot=False, timeout=5, done=lambda ctx, snap: len(ctx.window.views()) == 2)]
