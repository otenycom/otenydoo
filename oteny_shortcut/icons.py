"""Resolve Material Symbols and legacy FontAwesome 4.7 icon names in Python.

Reads ``LEGACY_FA_ICON_MAP`` from ``static/src/fields/fa_icon/fa_icons.js`` so
the JS icon picker and Python HTML/test helpers share one mapping table.
"""

from functools import cache
import os
import re

from odoo.addons.web.icons import ICONS as WEB_ICONS

_IGNORED_TOKENS = frozenset({"fa", "fa-fw", "oi", "oi-fw"})
_FA_ENTRY_RE = re.compile(r'"(fa-[\w-]+)"\s*:\s*"([\w-]+)"')


@cache
def legacy_fa_icon_map():
    js_path = os.path.join(
        os.path.dirname(__file__),
        "static",
        "src",
        "fields",
        "fa_icon",
        "fa_icons.js",
    )
    with open(js_path, encoding="utf-8") as js_file:
        return dict(_FA_ENTRY_RE.findall(js_file.read()))


def valid_material_icons():
    return WEB_ICONS


def resolve_icon(raw):
    """Normalize a stored icon value to a Material Symbols ``data-icon`` name."""
    if not raw or not isinstance(raw, str):
        return ""
    tokens = [tok for tok in raw.strip().split() if tok not in _IGNORED_TOKENS]
    if not tokens:
        return ""
    token = tokens[0]
    if token in WEB_ICONS:
        return token
    fa_map = legacy_fa_icon_map()
    if token in fa_map:
        return fa_map[token]
    if token.startswith("fa-"):
        candidate = token[3:].replace("-", "_")
        if candidate in WEB_ICONS:
            return candidate
    return token
