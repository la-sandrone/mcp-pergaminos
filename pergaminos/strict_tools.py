"""工具面硬化：首行带签名（≤160）+ 参数不对返回用法卡。

给**低层** MCP server 用（自己写 list_tools / call_tool 的那种）。
FastMCP 系用 strict_server.py（StrictServer），职责相同但换个入口。

用法：
    from strict_tools import harden, card
    return harden([Tool(...), ...])                  # list_tools 末尾
    ...
    bad = check(name, arguments)                     # call_tool 开头
    if bad: return [TextContent(type="text", text=bad)]
"""
from __future__ import annotations

_SPECS: dict[str, dict] = {}
_TYPE_ZH = {"string": "字符串", "integer": "整数", "number": "数字",
            "boolean": "布尔", "array": "数组", "object": "对象"}


def _schema(tool) -> dict:
    return getattr(tool, "input_schema", None) or getattr(tool, "inputSchema", None) or {}


def _summary(desc: str) -> str:
    for line in (desc or "").splitlines():
        s = line.strip()
        if not s or s.startswith("⚠️"):
            continue
        if len(s) >= 3 and len(set(s)) == 1 and s[0] in "═─=-":
            continue
        # ⚠️ 警告语不占首行预算：截到第一个 ⚠️ 之前（原全文仍完整保留在首行之后）
        warn = s.find("⚠️")
        if warn > 0:
            s = s[:warn].rstrip("。，、 ")
        return s
    return ""


def _first_line(name: str, required: list, props: dict, summary: str) -> str:
    # 描述里已经手写了签名（`name(...) → ...`）就别再加一层，否则会出现
    # "fetch_rendered(url, 可选: max_length) → fetch_rendered(url, max_length?) → …"
    if summary.startswith(name + "("):
        return summary if len(summary) <= 160 else summary[:157] + "…"
    opt = [p for p in props if p not in required]
    inner = ", ".join(required)
    if opt:
        inner = (inner + ", " if inner else "") + "可选: " + ", ".join(opt)
    line = f"{name}({inner}) → {summary}" if summary else f"{name}({inner})"
    if len(line) <= 160:
        return line
    line2 = f"{name}({', '.join(required)}) → {summary}" if summary else f"{name}({required and ', '.join(required)})"
    return line2 if len(line2) <= 160 else line2[:157] + "…"


def harden(tools: list) -> list:
    """改首行 + 缓存参数规格（call_tool 用同一份真相源做校验）。"""
    for tool in tools:
        schema = _schema(tool)
        props = schema.get("properties") or {}
        required = list(schema.get("required") or [])
        first = _first_line(tool.name, required, props, _summary(tool.description or ""))
        tool.description = first + "\n" + (tool.description or "")
        _SPECS[tool.name] = {"props": props, "required": required,
                             "schema": schema, "first": first}
    return tools


def card(name: str | None, *, missing=(), unknown=(), note: str = "") -> str:
    if name is None or name not in _SPECS:
        lines = ["[E_TOOL] 未知工具"]
        if _SPECS:
            lines.append("")
            lines.append("本 server 提供:")
            lines.extend("  - " + s["first"] for s in _SPECS.values())
        return "\n".join(lines)
    spec = _SPECS[name]
    title = f"[E_ARGS] {name}"
    if missing:
        title += "：缺少 " + ", ".join(missing)
    if unknown:
        title += "：多余 " + ", ".join(unknown)
    lines = [title]
    if note:
        lines.append(note)
    lines += ["", "用法: " + spec["first"]]
    if spec["props"]:
        lines.append("参数（标「必填」的不能省）:")
        for p, schema in spec["props"].items():
            flag = "必填" if p in spec["required"] else "可选"
            t = _TYPE_ZH.get(schema.get("type", ""), schema.get("type", "any"))
            default = f"，默认 {schema['default']!r}" if "default" in schema else ""
            lines.append(f"  {p}: {t}  （{flag}{default}）")
    others = [n for n in _SPECS if n != name]
    if others:
        lines.append("本 server 的其他工具:")
        lines.extend("  - " + _SPECS[n]["first"] for n in others)
    return "\n".join(lines)


def check(name: str, arguments: dict) -> str | None:
    """返回非 None = 参数不对，直接把这串文本作为工具结果返回。"""
    if name not in _SPECS:
        return card(None)
    spec = _SPECS[name]
    unknown = [k for k in arguments if k not in spec["props"]]
    missing = [k for k in spec["required"]
               if arguments.get(k) is None or (isinstance(arguments.get(k), str) and not arguments[k].strip())]
    if unknown or missing:
        return card(name, missing=missing, unknown=unknown, note="参数不完整或写错了。")
    return None
