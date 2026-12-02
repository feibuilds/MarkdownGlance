from mdglance_probe import phase
def go(ctx): ctx.window.run_command('quit_repro', {'mode': 'deferred'})
PHASES = [phase('built', action=go, screenshot=True, timeout=5, done=lambda ctx, snap: len(ctx.window.views()) == 2)]
