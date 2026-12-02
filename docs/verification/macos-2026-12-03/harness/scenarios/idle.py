"""Nothing: load, then exit."""
from mdglance_probe import phase
PHASES = [phase("idle", screenshot=False, done=lambda ctx, snap: True)]
