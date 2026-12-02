"""The package's own unit and state tests, run by Sublime Text's plugin host."""

import io
import os
import platform
import sys
import unittest

import sublime

from mdglance_probe import phase

RESULT = {}


def run(ctx):
    package = os.path.join(sublime.packages_path(), "MarkdownGlance")
    suite = unittest.defaultTestLoader.discover(
        os.path.join(package, "tests"), pattern="test_*.py",
        top_level_dir=sublime.packages_path(),
    )
    out = io.StringIO()
    result = unittest.TextTestRunner(stream=out, verbosity=2).run(suite)
    import markdown
    import pymdownx
    RESULT.update(
        python=sys.version, platform=platform.platform(), sublime=sublime.version(),
        markdown=markdown.__version__, pymdownx=getattr(pymdownx, "__version__", "?"),
        run=result.testsRun, failures=len(result.failures), errors=len(result.errors),
        skipped=len(result.skipped), ok=result.wasSuccessful(),
    )
    ctx.write("suite-output.json", dict(RESULT, output=out.getvalue()))


PHASES = [
    phase("suite", action=run, screenshot=False, timeout=300,
          done=lambda ctx, snap: bool(RESULT),
          check=lambda ctx, snap: {
              "suite passed ({run} run, {failures} failures, {errors} errors, {skipped} skipped)".format(**RESULT): RESULT["ok"],
          }),
]
