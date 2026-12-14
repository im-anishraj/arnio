"""Shared presentation for self-contained, offline reports."""

from __future__ import annotations

from html import escape
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable


def _table(headers: tuple[str, ...], rows: Iterable[tuple[object, ...]]) -> str:
    head = "".join(f'<th scope="col">{escape(label)}</th>' for label in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{escape(str(value))}</td>" for value in row) + "</tr>"
        for row in rows
    )
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def _page(title: str, intro: str, content: str, *, styles: str = "") -> str:
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>Arnio · {escape(title)}</title><style>"
        "body{font:16px/1.55 system-ui,sans-serif;color:#182b39;background:#f7f9fa;margin:0}"
        "main{max-width:68rem;margin:auto;padding:4vw}header{border-top:4px solid #007463;padding-top:1rem}"
        "b{color:#006657;letter-spacing:.08em}h1{margin:.4em 0 0}h2{font-size:1.2rem;margin-top:2rem}"
        ".scroll,pre{overflow:auto}table{width:100%;border-collapse:collapse;background:white}"
        "th,td{text-align:left;padding:.6rem .9rem;border-bottom:1px solid #d6e1e7}th{background:#e2efed}"
        "details{padding:1rem;background:white;border-bottom:1px solid #d6e1e7;overflow-wrap:anywhere}"
        "summary{font-weight:600;cursor:pointer}pre{background:#122f38;color:#efffff;padding:1rem}"
        f"{styles}</style><main><header><b>ARNIO</b>"
        f"<h1>{escape(title)}</h1><p>{escape(intro)}</p></header>{content}</main></html>"
    )
