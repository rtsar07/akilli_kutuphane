"""Safe HTML template rendering engine for MVC Views."""

import html
import os
from typing import Any

import config


def e(value: Any) -> str:
    """Escape any value safely for HTML output."""
    if value is None:
        return ""
    return html.escape(str(value), quote=True)


def render_view(template_name: str, context: dict[str, Any] | None = None, layout: str | None = "layouts/base.html") -> str:
    """Render a view template using Python format-safe placeholders or Python view templates.

    Templates in `views/` are `.html` files using standard `{placeholder}` substitution OR
    callable view builders. Wait: to support loops/conditions cleanly without brittle string hacks,
    each view file can contain clean Python-rendered sections OR we can implement a compact,
    safe Jinja-like micro-engine supporting `{{ expr }}`, `{% if ... %}`, `{% for ... %}`, and `{% include ... %}`!
    """
    ctx = dict(context or {})
    ctx["e"] = e
    content = _render_template_file(template_name, ctx)
    if layout:
        ctx["content"] = content
        return _render_template_file(layout, ctx)
    return content


def _render_template_file(relative_path: str, ctx: dict[str, Any]) -> str:
    full_path = os.path.join(config.VIEWS_DIR, relative_path.replace("/", os.sep))
    with open(full_path, "r", encoding="utf-8") as fh:
        source = fh.read()
    return _evaluate_template(source, ctx)


def _evaluate_template(source: str, ctx: dict[str, Any]) -> str:
    """Compile a minimal Jinja-style template ({{ var }}, {{ raw(var) }}, {% if %}, {% for %}) into Python."""
    import re

    token_re = re.compile(r"(\{\{.*?\}\}|\{%.*?%\})", re.DOTALL)
    tokens = token_re.split(source)

    code_lines = [
        "def _render(__ctx, _escape, _include):",
        "    _out = []",
        "    _append = _out.append",
        "    locals().update(__ctx)",
    ]
    # Expose context keys cleanly via dict lookup helper or direct assignment:
    for key in ctx.keys():
        if key.isidentifier() and not key.startswith("_"):
            code_lines.append(f"    {key} = __ctx.get({key!r})")

    indent = 1

    def pad() -> str:
        return "    " * indent

    for token in tokens:
        if not token:
            continue
        if token.startswith("{{") and token.endswith("}}"):
            expr = token[2:-2].strip()
            if expr.startswith("raw(") and expr.endswith(")"):
                inner = expr[4:-1].strip()
                code_lines.append(f"{pad()}_append(str({inner} if ({inner}) is not None else ''))")
            else:
                code_lines.append(f"{pad()}_append(_escape({expr}))")
        elif token.startswith("{%") and token.endswith("%}"):
            stmt = token[2:-2].strip()
            if stmt.startswith("if "):
                code_lines.append(f"{pad()}{stmt}:")
                indent += 1
            elif stmt.startswith("elif "):
                indent = max(1, indent - 1)
                code_lines.append(f"{pad()}{stmt}:")
                indent += 1
            elif stmt == "else":
                indent = max(1, indent - 1)
                code_lines.append(f"{pad()}else:")
                indent += 1
            elif stmt in ("endif", "endfor"):
                indent = max(1, indent - 1)
            elif stmt.startswith("for "):
                code_lines.append(f"{pad()}{stmt}:")
                indent += 1
            elif stmt.startswith("include "):
                inc_name = stmt[8:].strip().strip("'\"")
                code_lines.append(f"{pad()}_append(_include({inc_name!r}, __ctx))")
        else:
            code_lines.append(f"{pad()}_append({token!r})")

    code_lines.append("    return ''.join(_out)")
    compiled_source = "\n".join(code_lines)

    namespace: dict[str, Any] = {
        "len": len,
        "min": min,
        "max": max,
        "int": int,
        "str": str,
        "enumerate": enumerate,
        "range": range,
        "abs": abs,
    }
    exec(compiled_source, namespace)
    return namespace["_render"](ctx, e, _render_template_file)
