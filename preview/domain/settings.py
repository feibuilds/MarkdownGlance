from typing import Any, Callable, Mapping, Optional, Tuple

from .contracts import RenderSettings


# What `auto_open_preview` may say. "off" is the default; the other two name
# the mode the preview opens in, the way the two open commands do.
AUTO_OPEN_MODES = ("off", "side_by_side", "full_screen")


def _number(
    values: Mapping[str, Any],
    key: str,
    default: Any,
    minimum: float,
    maximum: float,
    integer: bool,
    warn: Callable[[str], None],
) -> Any:
    value = values.get(key, default)
    expected = int if integer else (int, float)
    if isinstance(value, bool) or not isinstance(value, expected):
        warn("Invalid setting {!r}; using default".format(key))
        return default
    value = max(minimum, min(maximum, value))
    return int(value) if integer else float(value)


def _boolean(
    values: Mapping[str, Any],
    key: str,
    default: bool,
    warn: Callable[[str], None],
) -> bool:
    value = values.get(key, default)
    if not isinstance(value, bool):
        warn("Invalid setting {!r}; using default".format(key))
        return default
    return value


def _choice(
    values: Mapping[str, Any],
    key: str,
    default: str,
    choices: Tuple[str, ...],
    warn: Callable[[str], None],
) -> str:
    value = values.get(key, default)
    if value not in choices:
        warn("Invalid setting {!r}; using default".format(key))
        return default
    return value


def _https_server(
    values: Mapping[str, Any],
    key: str,
    default: str,
    warn: Callable[[str], None],
) -> str:
    """A server the preview will send document text to: HTTPS, or the default."""
    value = values.get(key, default)
    if not isinstance(value, str) or not value.startswith("https://"):
        warn("Invalid setting {!r}; using default".format(key))
        return default
    return value.rstrip("/")


def _path(
    values: Mapping[str, Any],
    key: str,
    default: str,
    warn: Callable[[str], None],
) -> str:
    """A path to an executable the preview may run: a string, or the default.

    Only a path; the arguments it is run with are the package's own, so this
    cannot become an arbitrary command line.
    """
    value = values.get(key, default)
    if not isinstance(value, str):
        warn("Invalid setting {!r}; using default".format(key))
        return default
    return value


GENERIC_FAMILIES = frozenset(
    ("serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui")
)


def _font_family(
    values: Mapping[str, Any],
    key: str,
    default: str,
    warn: Callable[[str], None],
) -> str:
    """Font names for body text, as the CSS `font-family` list they become.

    The list is written into the preview's stylesheet, so a name may hold only
    letters, digits, spaces, hyphens, underscores and dots: nothing that could
    close the declaration or the `<style>` around it. Names are quoted, except
    the generic families, which a quote would turn into a font called that.
    """
    value = values.get(key, default)
    if not isinstance(value, str):
        warn("Invalid setting {!r}; using default".format(key))
        return default
    names = [name.strip().strip("\"'").strip() for name in value.split(",")]
    names = [name for name in names if name]
    if not all(char.isalnum() or char in " -_." for name in names for char in name):
        warn("Invalid setting {!r}; using default".format(key))
        return default
    return ", ".join(
        name.lower() if name.lower() in GENERIC_FAMILIES else '"{}"'.format(name)
        for name in names
    )


def _color_scheme(
    values: Mapping[str, Any],
    key: str,
    default: str,
    warn: Callable[[str], None],
) -> str:
    """A colour scheme as Sublime Text's own `color_scheme` setting names one:
    a file name, a `Packages/...` path, or `auto`. Whether it exists is the
    adapter's question, since only Sublime Text can answer it."""
    value = values.get(key, default)
    if not isinstance(value, str):
        warn("Invalid setting {!r}; using default".format(key))
        return default
    return value.strip()


def parse_settings(
    values: Mapping[str, Any], warn: Optional[Callable[[str], None]] = None
) -> RenderSettings:
    report = warn or (lambda message: None)
    defaults = RenderSettings()
    return RenderSettings(
        update_delay_ms=_number(
            values, "update_delay_ms", defaults.update_delay_ms, 0, 5000, True, report
        ),
        enable_mermaid=_boolean(
            values, "enable_mermaid", defaults.enable_mermaid, report
        ),
        mermaid_server=_https_server(
            values, "mermaid_server", defaults.mermaid_server, report
        ),
        mermaid_renderer_path=_path(
            values, "mermaid_renderer_path", defaults.mermaid_renderer_path, report
        ),
        mermaid_look=_choice(
            values,
            "mermaid_look",
            defaults.mermaid_look,
            ("classic", "neo"),
            report,
        ),
        mermaid_timeout_seconds=_number(
            values,
            "mermaid_timeout_seconds",
            defaults.mermaid_timeout_seconds,
            1,
            120,
            False,
            report,
        ),
        enable_math=_boolean(values, "enable_math", defaults.enable_math, report),
        math_server=_https_server(values, "math_server", defaults.math_server, report),
        allow_insecure_remote_images=_boolean(
            values,
            "allow_insecure_remote_images",
            defaults.allow_insecure_remote_images,
            report,
        ),
        remote_timeout_seconds=_number(
            values,
            "remote_timeout_seconds",
            defaults.remote_timeout_seconds,
            1,
            120,
            False,
            report,
        ),
        enable_svg=_boolean(values, "enable_svg", defaults.enable_svg, report),
        svg_renderer_path=_path(
            values, "svg_renderer_path", defaults.svg_renderer_path, report
        ),
        svg_timeout_seconds=_number(
            values,
            "svg_timeout_seconds",
            defaults.svg_timeout_seconds,
            1,
            120,
            False,
            report,
        ),
        remote_max_bytes=_number(
            values,
            "remote_max_bytes",
            defaults.remote_max_bytes,
            1024,
            100 * 1024 * 1024,
            True,
            report,
        ),
        remote_max_dimension=_number(
            values,
            "remote_max_dimension",
            defaults.remote_max_dimension,
            16,
            32768,
            True,
            report,
        ),
        table_max_columns=_number(
            values,
            "table_max_columns",
            defaults.table_max_columns,
            8,
            400,
            True,
            report,
        ),
        enable_syntax_highlighting=_boolean(
            values,
            "enable_syntax_highlighting",
            defaults.enable_syntax_highlighting,
            report,
        ),
        enable_toc=_boolean(values, "enable_toc", defaults.enable_toc, report),
        toc_minimum_length=_number(
            values,
            "toc_minimum_length",
            defaults.toc_minimum_length,
            0,
            10 * 1024 * 1024,
            True,
            report,
        ),
        toc_minimum_headings=_number(
            values,
            "toc_minimum_headings",
            defaults.toc_minimum_headings,
            0,
            10000,
            True,
            report,
        ),
        auto_width=_boolean(values, "auto_width", defaults.auto_width, report),
        font_family=_font_family(values, "font_family", defaults.font_family, report),
        color_scheme=_color_scheme(
            values, "color_scheme", defaults.color_scheme, report
        ),
        auto_open_preview=_choice(
            values,
            "auto_open_preview",
            defaults.auto_open_preview,
            AUTO_OPEN_MODES,
            report,
        ),
        debug_logging=_boolean(values, "debug_logging", defaults.debug_logging, report),
    )
