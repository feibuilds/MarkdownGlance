"""A preview link opens through the folder link the document was reached by (7de5578).

On macOS the scratch directory is itself reached through a system link,
/tmp -> /private/tmp, so the document is opened as
/tmp/.../project/docs/a.md where docs links to ../store. Clicking `b.md`
should open /tmp/.../project/docs/b.md (the spelling inside the project), and
`../outside.md`, which climbs out of the linked folder, should open the file
at its real location, /private/tmp/.../outside.md.

The click is replayed by handing the preview's own href for the link to
`container.handle_link`, which is what the phantom's on_navigate does.
"""

import os
import re

from mdglance_probe import phase

STATE = {}


def _build(ctx):
    base = os.path.join(ctx.evidence, "links")
    store = os.path.join(base, "store")
    project = os.path.join(base, "project")
    os.makedirs(store)
    os.makedirs(project)
    with open(os.path.join(store, "a.md"), "w") as f:
        f.write("# Alpha\n\nSee [the neighbour](b.md) and [the outside](../outside.md).\n")
    with open(os.path.join(store, "b.md"), "w") as f:
        f.write("# Beta\n\nNeighbour.\n")
    with open(os.path.join(base, "outside.md"), "w") as f:
        f.write("# Outside\n")
    os.symlink("../store", os.path.join(project, "docs"))
    real = os.path.realpath(base)
    # Spell the base through /tmp when it lives under /private/tmp.
    logical = real[len("/private"):] if real.startswith("/private/tmp/") else real
    STATE.update(real=real, logical=logical)
    return logical


def start(ctx):
    ctx.run("close_all")
    logical = _build(ctx)
    project = os.path.join(logical, "project")
    ctx.window.set_project_data({"folders": [{"path": project}]})
    ctx.view = ctx.window.open_file(os.path.join(project, "docs", "a.md"))
    ctx._preview_pending = True
    ctx.note("opened " + os.path.join(project, "docs", "a.md"))


def _click(ctx, target):
    from MarkdownGlance.preview.adapter.container import container

    session = ctx.session()
    stage = container.manager.stage(ctx.window.id())
    document = session.last_document
    index = list(document.links).index(target)
    hrefs = re.findall(r'href="(subl:mdglance_open_relative [^"]*)"', document.body_html)
    href = next(h.replace("&quot;", '"') for h in hrefs if '"path":{}'.format(index) in h.replace("&quot;", '"'))
    STATE["href_" + target] = href
    STATE["source_file"] = ctx.view.file_name()
    STATE["base_path"] = session.base_path
    before = {v.id() for v in ctx.window.views()}
    container.handle_link(stage.surface, href)
    STATE["opened_" + target] = [
        v.file_name() for v in ctx.window.views() if v.id() not in before
    ]
    ctx.note("clicked {} -> {}".format(target, STATE["opened_" + target]))


def click_b(ctx):
    _click(ctx, "b.md")


def click_out(ctx):
    _click(ctx, "../outside.md")


def _opened(target):
    return lambda ctx, snap: bool(STATE.get("opened_" + target))


def check_rendered(ctx, snap):
    return {
        "source opened through /tmp and the docs link": (ctx.view.file_name() or "").endswith(
            "/project/docs/a.md") and (ctx.view.file_name() or "").startswith("/tmp/"),
        "two relative links": snap["body_html"].count("subl:mdglance_open_relative") == 2,
    }


def check_b(ctx, snap):
    opened = STATE.get("opened_b.md") or [None]
    expected = os.path.join(STATE["logical"], "project", "docs", "b.md")
    ctx.write("links-state.json", dict(STATE, expected_b=expected))
    return {"b.md opens as " + expected: opened[0] == expected}


def check_out(ctx, snap):
    opened = STATE.get("opened_../outside.md") or [None]
    expected = os.path.join(STATE["real"], "outside.md")
    ctx.write("links-state.json", dict(STATE, expected_out=expected))
    return {"../outside.md opens at its real path " + expected: opened[0] == expected}


PHASES = [
    phase("rendered", action=start, done=lambda ctx, snap: ctx.settled(snap), check=check_rendered),
    phase("click-b", action=click_b, done=_opened("b.md"), check=check_b, timeout=15),
    phase("click-out", action=click_out, done=_opened("../outside.md"), check=check_out, timeout=15),
]
