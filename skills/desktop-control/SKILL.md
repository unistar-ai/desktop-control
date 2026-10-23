---
name: desktop-control
description: See and operate Windows desktop apps — screenshot the full screen or a single window (works even when the window is covered by others), find and focus windows, click, scroll, and type text including Chinese
whenToUse: When the user asks to look at or operate a GUI window (QQ, WeChat, browsers, any desktop app) — reading its content, clicking, typing, scrolling
---

# Desktop control via pc-tools

The script is `${KIMI_SKILL_DIR}/../../desktop.py` (the repository root is two levels above this file). Run it with any Python ≥ 3.9 that has Pillow installed (check with `python -c "import PIL"`). Every command prints one JSON object; on failure it prints `{"error": ...}` and exits 1.

## Commands

- `find --title TEXT` — list visible windows whose title contains TEXT, with screen rectangles
- `shot [--title TEXT] [--method auto|printwindow|screen] [--out PATH]` — capture one window (or the full virtual screen without `--title`). With a title, the default captures the window's own content even when it is covered by other windows; `screen` grabs its on-screen area instead
- `focus --title TEXT` — restore and bring the window to the foreground
- `move X Y` / `click [X Y] [--button left|right|middle] [--double] [--restore] [--if-idle SECONDS]` / `scroll N [--x X --y Y]`
- `type "text" [--method sendinput|message] [--title W]` — full Unicode, Chinese included
- `key "ctrl+c"` — modifiers: ctrl, alt, shift, win
- `idle` — how many seconds since the user last touched mouse/keyboard

`--restore` puts the user's cursor back after a click; `--if-idle N` waits until the human has been idle for N seconds first. Use both on a machine the user is actively using. `--method message` posts the event straight to the window (cursor never moves, window can stay in the background) — but it does NOT work on apps that render through Direct3D/DirectX themselves (QQ NT, games): they ignore posted input. Test on the target app with one harmless click and verify by screenshot before relying on it.

## Operating loop

1. `find` the target window, then `shot --title` it and read the PNG.
2. Decide ONE action, perform it, then `shot` again to verify the result before the next action. Never chain blind clicks.
3. Before clicking or typing, `focus` the window first: a screenshot sees through covering windows, but input does not — a click lands on whatever is on top at those coordinates. After focusing, confirm the target really is visible (a fresh `shot --method screen` shows what is actually on top). A full-screen/borderless game stays on top even after `focus` succeeds — do NOT click in that case; ask the user to leave the game first.

## Coordinates

- Coordinates are physical pixels of the whole virtual screen. The origin is the top-left of the primary monitor; other monitors can have negative coordinates.
- The screenshot you read back may be downscaled. Compute the scale factor from the JSON `width`/`height` versus what you see, and scale target coordinates back up before clicking.

## Safety

- Prefer `type` over pressing keys one by one for text.
- If the target window is minimized, `focus` it first — a minimized window cannot be captured either.
- Do not operate full-screen games, and stop to ask the user when the screen does not match what you expected.
