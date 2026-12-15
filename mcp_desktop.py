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
     "description": "Capture the screen or one window to PNG. Returns the image rect in global physical pixels. With a window, auto tries PrintWindow and reports fallback=true if it had to capture the screen area instead.",
     "inputSchema": {"type": "object", "properties": {
         "title": {"type": "string", "description": "Window title substring; ambiguous matches are rejected"},
         "hwnd": {"type": "integer", "description": "Exact window handle, preferred when titles are ambiguous"},
         "exact": {"type": "boolean", "default": False},
         "method": {"type": "string", "enum": ["auto", "printwindow", "screen"], "default": "auto"},
         "out": {"type": "string", "description": "Output PNG path; omit for an auto name under desktop-control/shots"}}}},
    {"name": "find_window",
     "description": "List visible top-level windows with title, HWND and global screen rectangles.",
     "inputSchema": {"type": "object", "properties": {
         "title": {"type": "string", "description": "Substring to match; empty lists all visible windows"},
         "exact": {"type": "boolean", "default": False}},
        "required": ["title"]}},
    {"name": "focus_window",
     "description": "Restore and foreground one window by unambiguous title or exact HWND; verifies the foreground result.",
     "inputSchema": {"type": "object", "properties": {
         "title": {"type": "string"}, "hwnd": {"type": "integer"},
         "exact": {"type": "boolean", "default": False}}}},
    {"name": "mouse_move",
     "description": "Move the pointer to global physical screen coordinates.",
     "inputSchema": {"type": "object", "properties": {
         "x": {"type": "integer"}, "y": {"type": "integer"},
         "if_idle": {"type": "number", "default": 0}}, "required": ["x", "y"]}},
    {"name": "mouse_click",
     "description": "Click at global physical coordinates. Coordinates must be supplied together. Supports cursor restore, idle guard, and message mode for compatible apps.",
     "inputSchema": {"type": "object", "properties": {
         "x": {"type": "integer"}, "y": {"type": "integer"},
         "button": {"type": "string", "enum": ["left", "right", "middle"], "default": "left"},
         "double": {"type": "boolean", "default": False},
         "method": {"type": "string", "enum": ["sendinput", "message"], "default": "sendinput"},
         "title": {"type": "string"}, "hwnd": {"type": "integer"},
         "restore": {"type": "boolean", "default": False},
         "if_idle": {"type": "number", "default": 0}}}},
    {"name": "mouse_scroll",
     "description": "Scroll the wheel; positive clicks scroll up. Supports cursor restore, idle guard, and message mode for compatible apps.",
     "inputSchema": {"type": "object", "properties": {
         "clicks": {"type": "integer"}, "x": {"type": "integer"}, "y": {"type": "integer"},
         "method": {"type": "string", "enum": ["sendinput", "message"], "default": "sendinput"},
         "title": {"type": "string"}, "hwnd": {"type": "integer"},
         "restore": {"type": "boolean", "default": False},
         "if_idle": {"type": "number", "default": 0}},
        "required": ["clicks"]}},
    {"name": "type_text",
     "description": "Type full Unicode into the focused control, or post text to a compatible window in message mode.",
     "inputSchema": {"type": "object", "properties": {
         "text": {"type": "string"},
         "method": {"type": "string", "enum": ["sendinput", "message"], "default": "sendinput"},
         "title": {"type": "string"}, "hwnd": {"type": "integer"},
         "if_idle": {"type": "number", "default": 0}}, "required": ["text"]}},
    {"name": "key_press",
     "description": "Press a key or combo, e.g. enter or ctrl+c. Modifiers: ctrl, alt, shift, win.",
     "inputSchema": {"type": "object", "properties": {
         "combo": {"type": "string"}, "if_idle": {"type": "number", "default": 0}},
        "required": ["combo"]}},
    {"name": "user_idle",
     "description": "Return seconds since the user's last mouse or keyboard input.",
     "inputSchema": {"type": "object", "properties": {}}},
]


def _wait(a, method="sendinput"):
    if a.get("if_idle", 0) and method == "sendinput":
        D.wait_idle(a["if_idle"])


def _move(**a):
    _wait(a)
    return D.move(a["x"], a["y"])


def _click(**a):
    method = a.get("method", "sendinput")
    _wait(a, method)
    return D.click(a.get("x"), a.get("y"), a.get("button", "left"), a.get("double", False),
                   method, a.get("title"), a.get("hwnd"), a.get("restore", False))


def _scroll(**a):
    method = a.get("method", "sendinput")
    _wait(a, method)
    return D.scroll(a["clicks"], a.get("x"), a.get("y"), method, a.get("title"),
                    a.get("hwnd"), a.get("restore", False))


def _type(**a):
    method = a.get("method", "sendinput")
    _wait(a, method)
    return D.type_text(a["text"], method, a.get("title"), a.get("hwnd"))


def _key(**a):
    _wait(a)
    return D.key(a["combo"])


DISPATCH = {
    "screen_shot": lambda **a: D.shot(out=a.get("out"), title=a.get("title"),
                                      method=a.get("method", "auto"), hwnd=a.get("hwnd"),
                                      exact=a.get("exact", False)),
    "find_window": lambda **a: {"windows": D.find_windows(a.get("title", ""),
                                                           exact=a.get("exact", False))},
    "focus_window": lambda **a: D.focus_window(a.get("title"), a.get("hwnd"), a.get("exact", False)),
    "mouse_move": _move,
    "mouse_click": _click,
    "mouse_scroll": _scroll,
    "type_text": _type,
    "key_press": _key,
    "user_idle": lambda **a: {"idle_seconds": round(D.idle_seconds(), 2)},
}


def handle(req):
    method = req.get("method")
    params = req.get("params") or {}
    if method == "initialize":
        return {"protocolVersion": params.get("protocolVersion", PROTOCOL),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "desktop-control", "version": "0.1.0"}}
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
