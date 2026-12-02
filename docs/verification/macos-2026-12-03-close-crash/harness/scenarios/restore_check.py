"""Second start after a quit with a preview open (hot_exit on): is it back? (ADR 0018)"""
from mdglance_probe import phase


def state(ctx):
    from MarkdownGlance.preview.adapter.container import container

    window = ctx.window
    stage = container.manager.stage(window.id())
    session = container.manager.get(stage.showing) if stage and stage.showing else None
    source = None
    if session is not None:
        source = next((v for v in window.views() if v.buffer_id() == session.source_buffer_id), None)
    return {
        "groups": window.num_groups(),
        "empty_groups": [g for g in range(window.num_groups()) if not window.sheets_in_group(g)],
        "surface": bool(stage and stage.surface and container.backend.is_alive(stage.surface)),
        "document": source.file_name() if source else None,
        "views": [v.file_name() or v.name() for v in window.views()],
        "record": window.settings().get("mdglance.window"),
    }


def check(ctx, snap):
    s = state(ctx)
    ctx.write("restore-state.json", s)
    return {
        "preview restored": s["surface"],
        "showing preview.md": (s["document"] or "").endswith("/preview.md"),
        "two groups, none empty": s["groups"] == 2 and not s["empty_groups"],
    }


PHASES = [phase("restored", timeout=20, done=lambda ctx, snap: state(ctx)["surface"], check=check)]
