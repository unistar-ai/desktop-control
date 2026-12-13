---
name: desktop-control
description: See and operate Windows desktop apps — screenshot the full screen or a single window by title or HWND, find and focus windows, click, scroll, and type text including Chinese
whenToUse: When the user asks to look at or operate a GUI window (QQ, WeChat, browsers, any desktop app) — reading its content, clicking, typing, scrolling
---

# Desktop control

Install from the desktop-control repository root with `python -m pip install .`, then run `desktop-control`. When using the skill directly from a repository checkout without installing, run `python ${KIMI_SKILL_DIR}/../../desktop.py` instead. The CLI requires Windows and Python ≥ 3.9; Pillow is its only dependency. Every command prints one JSON object; on failure it prints `{"error": ...}` and exits 1.

## Commands

- `find [--title TEXT] [--exact]` — list visible windows with title, HWND and global screen rectangles
- `shot [--title TEXT | --hwnd N] [--method auto|printwindow|screen] [--out PATH]` — capture one window, or the full virtual screen when neither selector is given
- `focus [--title TEXT | --hwnd N] [--exact]` — bring one window to the foreground (a minimized one is restored first; a maximized one stays maximized), then verify it became foreground
- `move X Y [--if-idle N]`
- `click [X Y] [--button left|right|middle] [--double] [--restore] [--if-idle N]`
- `scroll N [--x X --y Y] [--restore] [--if-idle N]`
- `click` / `scroll` / `type` also accept `--method message --title TEXT` or `--hwnd N` for compatible apps
- `type "text" [--if-idle N]` — full Unicode, Chinese included
- `key "ctrl+c" [--if-idle N]` — modifiers: ctrl, alt, shift, win
- `idle` — seconds since the user last touched mouse/keyboard

Title matches must be unambiguous. If a command reports multiple matching windows, choose one with `find`, then pass its exact `--hwnd`. X and Y must be supplied together.

`--restore` puts the user's cursor back after a click or scroll; `--if-idle N` waits until the human has been idle for N seconds first. Use both on a machine the user is actively using. `--method message` posts events straight to the window without moving the cursor, but Direct3D/DirectX apps such as QQ NT and games generally ignore posted input. Test with one harmless action and verify by screenshot before relying on it.

## Operating loop

1. `find` the target window, then `shot` it and read the PNG. Prefer `--hwnd` after the first lookup.
2. Decide ONE action, perform it, then `shot` again to verify the result before the next action. Never chain blind clicks.
3. `auto` tries PrintWindow first. If the result has `"fallback": true`, the image is a screen-area capture and may show an occluding app, not the target itself. Stop; focus the target and take an explicit `--method screen` shot before proceeding.
4. Before clicking or typing, `focus` the window first: a screenshot can see through covering windows, but input cannot. After focusing, confirm the target is visible with a fresh `--method screen` shot. A full-screen/borderless game can stay on top even after focus succeeds — do NOT click in that case; ask the user to leave the game first.

## Coordinates

- Coordinates are physical pixels of the whole virtual screen; other monitors can have negative coordinates.
- Every screenshot result includes `rect`: the image's global `[left, top, right, bottom]` bounds. Image pixel `(0, 0)` corresponds to global `(rect.left, rect.top)`, including for full-screen captures.
- The image you read may be downscaled. Convert a displayed pixel to original-image pixels using the JSON `width`/`height`, then add `rect.left` and `rect.top` before clicking.

## Safety

- Prefer `type` over pressing keys one by one for text.
- If the target window is minimized, `focus` it first — a minimized window cannot be captured either.
- Do not operate full-screen games, and stop to ask the user when the screen does not match what you expected.
