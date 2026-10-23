"""MCP stdio server exposing desktop.py as tools (newline-delimited JSON-RPC 2.0)."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import desktop as D

D.dpi_aware()

PROTOCOL = "2025-06-18"

TOOLS = [
    {"name": "screen_shot",
     "description": "Capture the screen (or one window by title substring) to a PNG file and return its path and size. With a title, the default method captures the window's own content even when it is covered by other windows.",
     "inputSchema": {"type": "object", "properties": {
         "title": {"type": "string", "description": "Substring of the window title to capture; omit for the full screen"},
         "method": {"type": "string", "enum": ["auto", "printwindow", "screen"], "default": "auto",
                    "description": "Only with title: auto/printwindow capture the window content itself; screen grabs its on-screen area (cheaper, but sees whatever covers it)"},
         "out": {"type": "string", "description": "Output PNG path; omit for an auto name under pc-tools/shots"}}}},
    {"name": "find_window",
     "description": "List visible top-level windows whose title contains the substring, with their screen rectangles.",
     "inputSchema": {"type": "object", "properties": {
         "title": {"type": "string", "description": "Substring to match; empty lists all visible windows"}},
        "required": ["title"]}},
    {"name": "focus_window",
     "description": "Bring the first window whose title contains the substring to the foreground.",
     "inputSchema": {"type": "object", "properties": {
         "title": {"type": "string"}}, "required": ["title"]}},
    {"name": "mouse_move",
     "description": "Move the mouse pointer to absolute screen coordinates (pixels).",
     "inputSchema": {"type": "object", "properties": {
         "x": {"type": "integer"}, "y": {"type": "integer"}}, "required": ["x", "y"]}},
    {"name": "mouse_click",
     "description": "Click at screen coordinates (or the current position when omitted). Coordinates are physical pixels, origin top-left of the primary screen.",
     "inputSchema": {"type": "object", "properties": {
         "x": {"type": "integer"}, "y": {"type": "integer"},
         "button": {"type": "string", "enum": ["left", "right", "middle"], "default": "left"},
         "double": {"type": "boolean", "default": False}}}},
    {"name": "mouse_scroll",
     "description": "Scroll the mouse wheel; positive clicks scroll up, negative scroll down. One click is one wheel notch.",
     "inputSchema": {"type": "object", "properties": {
         "clicks": {"type": "integer"}, "x": {"type": "integer"}, "y": {"type": "integer"}},
        "required": ["clicks"]}},
    {"name": "type_text",
     "description": "Type text into the focused control; full Unicode (including Chinese) via SendInput.",
     "inputSchema": {"type": "object", "properties": {
         "text": {"type": "string"}}, "required": ["text"]}},
    {"name": "key_press",
     "description": "Press a key or combo, e.g. \"enter\", \"ctrl+c\", \"alt+f4\". Modifiers: ctrl, alt, shift, win.",
     "inputSchema": {"type": "object", "properties": {
         "combo": {"type": "string"}}, "required": ["combo"]}},
]

DISPATCH = {
    "screen_shot": lambda **a: D.shot(out=a.get("out"), title=a.get("title"), method=a.get("method", "auto")),
    "find_window": lambda **a: {"windows": D.find_windows(a.get("title", ""))},
    "focus_window": lambda **a: D.focus_window(a["title"]),
    "mouse_move": lambda **a: D.move(a["x"], a["y"]),
    "mouse_click": lambda **a: D.click(a.get("x"), a.get("y"), a.get("button", "left"), a.get("double", False)),
    "mouse_scroll": lambda **a: D.scroll(a["clicks"], a.get("x"), a.get("y")),
    "type_text": lambda **a: D.type_text(a["text"]),
    "key_press": lambda **a: D.key(a["combo"]),
}


def handle(req):
    method = req.get("method")
    params = req.get("params") or {}
    if method == "initialize":
        return {"protocolVersion": params.get("protocolVersion", PROTOCOL),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "desktop", "version": "0.1.0"}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        name = params.get("name")
        fn = DISPATCH.get(name)
        if fn is None:
            return {"content": [{"type": "text", "text": f"unknown tool {name!r}"}], "isError": True}
        try:
            result = fn(**(params.get("arguments") or {}))
        except Exception as e:
            return {"content": [{"type": "text", "text": f"error: {e}"}], "isError": True}
        return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                "structuredContent": result}
    return None


def main():
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    sys.stdin.reconfigure(encoding="utf-8", newline="\n")
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        result = handle(req)
        if "id" not in req:
            continue
        if result is None:
            resp = {"jsonrpc": "2.0", "id": req["id"],
                    "error": {"code": -32601, "message": f"method not found: {req.get('method')}"}}
        else:
            resp = {"jsonrpc": "2.0", "id": req["id"], "result": result}
        out.write(json.dumps(resp, ensure_ascii=False) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
