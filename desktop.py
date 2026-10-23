"""Minimal desktop control for Windows: screenshot, window find/focus, mouse, keyboard.

CLI (every command prints one JSON object to stdout):

  python desktop.py shot [--title TEXT] [--out PATH]
  python desktop.py find [--title TEXT]
  python desktop.py focus --title TEXT
  python desktop.py move X Y
  python desktop.py click [X Y] [--button left|right|middle] [--double]
  python desktop.py scroll CLICKS [--x X] [--y Y]     # positive = wheel up
  python desktop.py type TEXT                          # full Unicode via SendInput
  python desktop.py key COMBO                          # e.g. "ctrl+c", "alt+f4", "enter"
"""

import argparse
import ctypes
import json
import sys
import time
from ctypes import wintypes
from pathlib import Path

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x1, 0x2, 0x4
MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x2, 0x4
MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP = 0x8, 0x10
MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP = 0x20, 0x40
MOUSEEVENTF_WHEEL = 0x800


def dpi_aware():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PER_MONITOR_DPI_AWARE
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", INPUT_UNION)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


PW_RENDERFULLCONTENT = 2


def _shot_printwindow(hwnd):
    """Capture a window's own content, even when it is covered by other windows."""
    gdi32 = ctypes.windll.gdi32
    if user32.IsIconic(hwnd):
        raise RuntimeError("window is minimized; focus it first")
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    if w <= 0 or h <= 0:
        raise RuntimeError("window has no valid size")
    src_dc = user32.GetWindowDC(hwnd)
    mem_dc = gdi32.CreateCompatibleDC(src_dc)
    bmp = gdi32.CreateCompatibleBitmap(src_dc, w, h)
    gdi32.SelectObject(mem_dc, bmp)
    try:
        if not user32.PrintWindow(hwnd, mem_dc, PW_RENDERFULLCONTENT):
            raise RuntimeError("PrintWindow failed")
        bi = BITMAPINFOHEADER()
        bi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bi.biWidth, bi.biHeight, bi.biPlanes, bi.biBitCount = w, -h, 1, 32
        buf = (ctypes.c_byte * (w * h * 4))()
        if not gdi32.GetDIBits(mem_dc, bmp, 0, h, buf, ctypes.byref(bi), 0):
            raise RuntimeError("GetDIBits failed")
        from PIL import Image
        return Image.frombuffer("RGB", (w, h), bytes(buf), "raw", "BGRX", 0, 1)
    finally:
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(hwnd, src_dc)


def _is_blank(img):
    return all(hi == 0 for _lo, hi in img.getextrema())


def shot(out=None, title=None, method="auto"):
    from PIL import ImageGrab
    img, used = None, "screen"
    rect = None
    if title:
        wins = find_windows(title)
        if not wins:
            raise RuntimeError(f"no visible window title contains {title!r}")
        rect = wins[0]["rect"]
        if method in ("auto", "printwindow"):
            try:
                img = _shot_printwindow(wins[0]["hwnd"])
                if _is_blank(img):
                    raise RuntimeError("PrintWindow returned a blank image")
                used = "printwindow"
            except Exception:
                if method == "printwindow":
                    raise
                img = None
    if img is None:
        bbox = tuple(rect) if rect else None
        img = ImageGrab.grab(bbox=bbox, include_layered_windows=True, all_screens=True)
        used = "screen"
    if not out:
        out = Path(__file__).parent / "shots" / f"shot-{int(time.time() * 1000)}.png"
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    return {"path": str(Path(out).resolve()), "width": img.width, "height": img.height, "method": used}


def send(*inputs):
    arr = (INPUT * len(inputs))(*inputs)
    n = user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
    if n != len(inputs):
        raise ctypes.WinError()


def _mouse(flag, data=0):
    return INPUT(INPUT_MOUSE, INPUT_UNION(mi=MOUSEINPUT(0, 0, data, flag, 0, 0)))


def _keybd(vk, scan, flags):
    return INPUT(INPUT_KEYBOARD, INPUT_UNION(ki=KEYBDINPUT(vk, scan, flags, 0, 0)))


def find_windows(title="", limit=50):
    needle = (title or "").lower()
    out = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        if len(out) >= limit or not user32.IsWindowVisible(hwnd):
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        if n == 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        t = buf.value
        if needle in t.lower():
            r = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            out.append({"hwnd": hwnd, "title": t, "rect": [r.left, r.top, r.right, r.bottom]})
        return True

    user32.EnumWindows(cb, 0)
    return out


def focus_window(title):
    wins = find_windows(title)
    if not wins:
        raise RuntimeError(f"no visible window title contains {title!r}")
    hwnd = wins[0]["hwnd"]
    fg = user32.GetForegroundWindow()
    cur = kernel32.GetCurrentThreadId()
    other = user32.GetWindowThreadProcessId(fg, None)
    user32.AttachThreadInput(cur, other, True)
    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    user32.SetForegroundWindow(hwnd)
    user32.BringWindowToTop(hwnd)
    user32.AttachThreadInput(cur, other, False)
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return {"ok": True, "title": wins[0]["title"], "rect": [r.left, r.top, r.right, r.bottom]}


def move(x, y):
    user32.SetCursorPos(int(x), int(y))
    return {"x": int(x), "y": int(y)}


# --- message-based input: PostMessage straight to the window, the user's cursor never moves ---

WM_MOUSEMOVE, WM_CHAR, WM_MOUSEWHEEL = 0x200, 0x102, 0x20A
BUTTON_MSGS = {"left": (0x201, 0x202), "right": (0x204, 0x205), "middle": (0x207, 0x208)}
MK_BUTTON = {"left": 0x1, "right": 0x2, "middle": 0x10}

user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostMessageW.restype = wintypes.BOOL
user32.RealChildWindowFromPoint.argtypes = [wintypes.HWND, wintypes.POINT]
user32.RealChildWindowFromPoint.restype = wintypes.HWND


def _resolve_hwnd(title=None, hwnd=None):
    if hwnd:
        return int(hwnd)
    wins = find_windows(title)
    if not wins:
        raise RuntimeError(f"no visible window title contains {title!r}")
    return wins[0]["hwnd"]


def _client_pt(hwnd, x, y):
    pt = wintypes.POINT(int(x), int(y))
    user32.ScreenToClient(hwnd, ctypes.byref(pt))
    return pt


def _deep_child_at(hwnd, x, y):
    cur, pt = hwnd, _client_pt(hwnd, x, y)
    while True:
        child = user32.RealChildWindowFromPoint(cur, pt)
        if not child or child == cur:
            break
        cur, pt = child, _client_pt(child, x, y)
    return cur, pt


def _post_text_target(top):
    """Where WM_CHAR should go: the browser widget for Electron apps, else the top window."""
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(child, _):
        buf = ctypes.create_unicode_buffer(64)
        ctypes.windll.user32.GetClassNameW(child, buf, 64)
        if buf.value == "Chrome_RenderWidgetHostHWND":
            found.append(child)
            return False
        return True

    user32.EnumChildWindows(top, cb, 0)
    return found[0] if found else top


def click(x=None, y=None, button="left", double=False, method="sendinput", title=None, hwnd=None,
          restore=False):
    if method == "message":
        top = _resolve_hwnd(title, hwnd)
        target, pt = _deep_child_at(top, x, y)
        lp = ((pt.y & 0xFFFF) << 16) | (pt.x & 0xFFFF)
        down, up = BUTTON_MSGS[button]
        user32.PostMessageW(target, WM_MOUSEMOVE, 0, lp)
        for _ in range(2 if double else 1):
            user32.PostMessageW(target, down, MK_BUTTON[button], lp)
            user32.PostMessageW(target, up, 0, lp)
        return {"clicked": button, "at": [int(x), int(y)], "double": bool(double),
                "method": "message", "target_hwnd": target}
    old = None
    if restore and x is not None and y is not None:
        old = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(old))
    if x is not None and y is not None:
        move(x, y)
    flags = {"left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
             "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
             "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP)}[button]
    seq = []
    for _ in range(2 if double else 1):
        seq.append(_mouse(flags[0]))
        seq.append(_mouse(flags[1]))
    send(*seq)
    if old is not None:
        user32.SetCursorPos(old.x, old.y)
    pos = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pos))
    return {"clicked": button, "at": [pos.x, pos.y], "double": bool(double), "restored": old is not None}


def scroll(clicks, x=None, y=None, method="sendinput", title=None, hwnd=None):
    if method == "message":
        top = _resolve_hwnd(title, hwnd)
        target, pt = _deep_child_at(top, x, y)
        lp = ((int(y) & 0xFFFF) << 16) | (int(x) & 0xFFFF)  # WM_MOUSEWHEEL takes screen coords
        wp = ((int(clicks) * 120) & 0xFFFF) << 16
        user32.PostMessageW(target, WM_MOUSEWHEEL, wp, lp)
        return {"scrolled": int(clicks), "method": "message", "target_hwnd": target}
    if x is not None and y is not None:
        move(x, y)
    delta = (int(clicks) * 120) & 0xFFFFFFFF
    send(_mouse(MOUSEEVENTF_WHEEL, delta))
    return {"scrolled": int(clicks)}


def type_text(text, method="sendinput", title=None, hwnd=None):
    if method == "message":
        top = _resolve_hwnd(title, hwnd)
        target = _post_text_target(top)
        data = text.encode("utf-16-le")
        for i in range(0, len(data), 2):
            user32.PostMessageW(target, WM_CHAR, data[i] | (data[i + 1] << 8), 0)
        return {"typed_chars": len(text), "method": "message", "target_hwnd": target}
    data = text.encode("utf-16-le")
    seq = []
    for i in range(0, len(data), 2):
        unit = data[i] | (data[i + 1] << 8)
        seq.append(_keybd(0, unit, KEYEVENTF_UNICODE))
        seq.append(_keybd(0, unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
    for i in range(0, len(seq), 64):
        send(*seq[i:i + 64])
    return {"typed_chars": len(text)}


# --- user-activity guard: only act when the human has been idle for N seconds ---

class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def idle_seconds():
    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
    user32.GetLastInputInfo(ctypes.byref(lii))
    return ((kernel32.GetTickCount() - lii.dwTime) & 0xFFFFFFFF) / 1000.0


def wait_idle(seconds, timeout=30.0):
    deadline = time.time() + timeout
    while idle_seconds() < seconds:
        if time.time() > deadline:
            raise RuntimeError(f"user stayed active; waited {timeout:.0f}s for {seconds}s idle")
        time.sleep(0.2)
    return {"idle_seconds": round(idle_seconds(), 2)}


VK = {"ctrl": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B,
      "enter": 0x0D, "esc": 0x1B, "tab": 0x09, "space": 0x20, "backspace": 0x08,
      "delete": 0x2E, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
      "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
      **{f"f{i}": 0x70 + i - 1 for i in range(1, 13)}}
EXTENDED = {"delete", "home", "end", "pageup", "pagedown", "up", "down", "left", "right"}


def _vk_of(name):
    if name in VK:
        return VK[name], name in EXTENDED
    if len(name) == 1 and name.isalnum():
        return ord(name.upper()), False
    raise RuntimeError(f"unknown key name {name!r}")


def key(combo):
    parts = [p.strip().lower() for p in combo.replace("-", "+").split("+") if p.strip()]
    if not parts:
        raise RuntimeError("empty key combo")
    mods, main = parts[:-1], parts[-1]
    downs, ups = [], []
    for m in mods:
        vk, ext = _vk_of(m)
        downs.append(_keybd(vk, 0, KEYEVENTF_EXTENDEDKEY if ext else 0))
        ups.insert(0, _keybd(vk, 0, (KEYEVENTF_EXTENDEDKEY if ext else 0) | KEYEVENTF_KEYUP))
    vk, ext = _vk_of(main)
    flag = KEYEVENTF_EXTENDEDKEY if ext else 0
    send(*(downs + [_keybd(vk, 0, flag), _keybd(vk, 0, flag | KEYEVENTF_KEYUP)] + ups))
    return {"pressed": combo}


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    dpi_aware()
    p = argparse.ArgumentParser(prog="desktop.py")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("shot")
    sp.add_argument("--title")
    sp.add_argument("--out")
    sp.add_argument("--method", choices=["auto", "printwindow", "screen"], default="auto",
                    help="with --title: printwindow captures the window even when covered; screen grabs its screen area")

    sp = sub.add_parser("find")
    sp.add_argument("--title", default="")
    sp.add_argument("--limit", type=int, default=50)

    sp = sub.add_parser("focus")
    sp.add_argument("--title", required=True)

    sp = sub.add_parser("move")
    sp.add_argument("x", type=int)
    sp.add_argument("y", type=int)

    sp = sub.add_parser("click")
    sp.add_argument("x", type=int, nargs="?")
    sp.add_argument("y", type=int, nargs="?")
    sp.add_argument("--button", choices=["left", "right", "middle"], default="left")
    sp.add_argument("--double", action="store_true")
    sp.add_argument("--method", choices=["sendinput", "message"], default="sendinput",
                    help="message posts clicks to the window without moving the user's cursor")
    sp.add_argument("--title", help="target window (required for --method message)")
    sp.add_argument("--hwnd", type=int, help="target window handle (alternative to --title)")
    sp.add_argument("--if-idle", type=float, default=0, metavar="SECONDS",
                    help="sendinput only: wait until the user has been idle this long")
    sp.add_argument("--restore", action="store_true",
                    help="sendinput only: put the cursor back where it was after clicking")

    sp = sub.add_parser("scroll")
    sp.add_argument("clicks", type=int)
    sp.add_argument("--x", type=int)
    sp.add_argument("--y", type=int)
    sp.add_argument("--method", choices=["sendinput", "message"], default="sendinput")
    sp.add_argument("--title")
    sp.add_argument("--hwnd", type=int)

    sp = sub.add_parser("type")
    sp.add_argument("text")
    sp.add_argument("--method", choices=["sendinput", "message"], default="sendinput")
    sp.add_argument("--title")
    sp.add_argument("--hwnd", type=int)
    sp.add_argument("--if-idle", type=float, default=0, metavar="SECONDS")

    sp = sub.add_parser("key")
    sp.add_argument("combo")
    sp.add_argument("--if-idle", type=float, default=0, metavar="SECONDS")

    sub.add_parser("idle")

    a = p.parse_args(argv)
    try:
        if a.cmd == "shot":
            r = shot(out=a.out, title=a.title, method=a.method)
        elif a.cmd == "find":
            r = {"windows": find_windows(a.title, a.limit)}
        elif a.cmd == "focus":
            r = focus_window(a.title)
        elif a.cmd == "move":
            r = move(a.x, a.y)
        elif a.cmd == "click":
            if a.if_idle and a.method == "sendinput":
                wait_idle(a.if_idle)
            r = click(a.x, a.y, a.button, a.double, a.method, a.title, a.hwnd, a.restore)
        elif a.cmd == "scroll":
            r = scroll(a.clicks, a.x, a.y, a.method, a.title, a.hwnd)
        elif a.cmd == "type":
            if a.if_idle and a.method == "sendinput":
                wait_idle(a.if_idle)
            r = type_text(a.text, a.method, a.title, a.hwnd)
        elif a.cmd == "key":
            if a.if_idle:
                wait_idle(a.if_idle)
            r = key(a.combo)
        elif a.cmd == "idle":
            r = {"idle_seconds": round(idle_seconds(), 2)}
        else:
            raise RuntimeError(f"unknown command {a.cmd}")
        print(json.dumps(r, ensure_ascii=False))
    except Exception as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        sys.exit(1)


if __name__ == "__main__":
    main()
