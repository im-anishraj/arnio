"""Rendering helpers shared by validation and profiling."""

from html import escape


def cell(value: object) -> str:
    """Keep literal text in a single Markdown table cell."""
    return (
        escape(str(value), quote=False)
        .replace("|", "&#124;")
        .replace("\r", "&#13;")
        .replace("\n", "&#10;")
    )
