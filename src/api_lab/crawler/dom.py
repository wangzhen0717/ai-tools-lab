from __future__ import annotations

import re
from collections.abc import Iterable

from lxml import etree, html as lxml_html

NOISE_TAGS = {
    "script",
    "style",
    "noscript",
    "svg",
    "nav",
    "footer",
    "aside",
    "form",
    "button",
    "input",
    "select",
    "textarea",
}

NOISE_TOKEN_RE = re.compile(
    r"(^|[-_])(nav|menu|sidebar|footer|share|comment|recommend|related|advert|ad|login|popup)([-_]|$)",
    re.IGNORECASE,
)

KEEP_ATTRS = ("id", "class", "itemprop", "role", "aria-label", "href", "src", "alt", "datetime")
MAX_ATTR_VALUE = 120
MAX_TEXT_SNIPPET = 80


def _should_drop(element: etree._Element) -> bool:
    if not isinstance(element.tag, str):
        return False
    if element.tag.lower() in NOISE_TAGS:
        return True

    for attr in ("id", "class"):
        value = element.attrib.get(attr, "")
        for token in re.split(r"\s+", value.strip()):
            if token and NOISE_TOKEN_RE.search(token):
                return True
    return False


def _drop_noise(root: etree._Element) -> None:
    for element in list(root.iter()):
        if element is root:
            continue
        if _should_drop(element):
            parent = element.getparent()
            if parent is not None:
                parent.remove(element)

    for comment in root.xpath("//comment()"):
        parent = comment.getparent()
        if parent is not None:
            parent.remove(comment)


def _format_attrs(element: etree._Element) -> str:
    parts: list[str] = []
    for key in KEEP_ATTRS:
        value = element.attrib.get(key)
        if not value:
            continue
        value = " ".join(value.split()) if key == "class" else value.strip()
        if not value:
            continue
        parts.append(f'{key}="{value[:MAX_ATTR_VALUE]}"')

    for key, value in element.attrib.items():
        if not key.startswith("data-"):
            continue
        value = value.strip()
        if value:
            parts.append(f'{key}="{value[:MAX_ATTR_VALUE]}"')

    return (" " + " ".join(parts)) if parts else ""


def _iter_head_meta(root: etree._Element) -> Iterable[str]:
    title = root.xpath("string(//head/title)")
    if title.strip():
        yield f'[title] {" ".join(title.split())[:MAX_TEXT_SNIPPET]}'

    for meta in root.xpath("//head/meta"):
        key = meta.attrib.get("name") or meta.attrib.get("property") or meta.attrib.get("itemprop")
        content = meta.attrib.get("content", "").strip()
        if key and content:
            yield f'[meta] {key}="{content[:MAX_ATTR_VALUE]}"'


def build_outline(html: str, max_chars: int = 20000) -> str:
    """Build a compact, reviewable DOM outline for selector planning."""
    if not html or not html.strip():
        return ""

    try:
        root = lxml_html.fromstring(html)
    except (etree.ParserError, ValueError):
        return ""

    _drop_noise(root)

    lines: list[str] = []
    state = {"chars": 0, "truncated": False}

    def append(line: str) -> None:
        if state["truncated"]:
            return
        if state["chars"] + len(line) + 1 > max_chars:
            lines.append("... [truncated]")
            state["truncated"] = True
            return
        lines.append(line)
        state["chars"] += len(line) + 1

    for line in _iter_head_meta(root):
        append(line)
    if lines:
        append("")

    body = root.find("body")
    start = body if body is not None else root

    def walk(element: etree._Element, depth: int) -> None:
        if state["truncated"]:
            return
        if not isinstance(element.tag, str):
            return

        attrs = _format_attrs(element)
        text = " ".join((element.text or "").split())
        if len(text) > MAX_TEXT_SNIPPET:
            text = text[:MAX_TEXT_SNIPPET] + "..."

        is_visible = bool(attrs or text)
        if is_visible:
            line = f"{'  ' * depth}<{element.tag}{attrs}>"
            if text:
                line += f" {text}"
            append(line)

        child_depth = depth + 1 if is_visible else depth
        for child in element:
            walk(child, child_depth)

    walk(start, 0)
    return "\n".join(lines)
