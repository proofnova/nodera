"""Render a portable observatory. The only executable content is the bundled template."""

import base64
import hashlib
import json
from importlib.resources import files


def _digest(template: str, tag: str) -> str:
    content = template.split(f"<{tag}>", 1)[1].split(f"</{tag}>", 1)[0]
    return base64.b64encode(hashlib.sha256(content.encode()).digest()).decode("ascii")


def render(report: dict) -> str:
    """Embed public experiment results as inert JSON in a self-contained HTML file."""
    template = files("nodera").joinpath("observatory.html").read_text(encoding="utf-8")
    for tag in ("style", "script"):
        template = template.replace(f"__{tag.upper()}_HASH__", _digest(template, tag))
    # An HTML parser treats a closing script tag as markup even inside a JSON string.
    # Interpolate last so report text can never affect the template or its CSP.
    data = json.dumps(report, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    escapes = {ord(c): f"\\u{ord(c):04x}" for c in "<>&\u2028\u2029"}
    return template.replace("__PUBLIC_REPORT__", data.translate(escapes))
