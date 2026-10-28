# desktop-control

**English**: Minimal Windows desktop control for AI agents — screenshot, window find/focus, mouse (move/click/scroll) and full-Unicode keyboard input (Chinese included), exposed as a CLI, an agent skill and an MCP (Model Context Protocol) server. Zero dependencies beyond Pillow; mouse/keyboard go through Win32 `SendInput` via `ctypes`. See below for full documentation (Chinese).

给 AI agent 当"手和眼睛"的 Windows 桌面控制小工具：**截图、窗口查找/置顶、鼠标（移动/点击/滚轮）、键盘（全 Unicode，直接打中文）**。

三种用法：命令行脚本（什么 agent 都能通过 shell 调用）、agent skill，或者 MCP server（Kimi Code / Claude Desktop 等 MCP 客户端原生挂载）。

## 特点

- **几乎零依赖**：只有截图需要 Pillow；鼠标键盘是纯 `ctypes` 调 Win32 `SendInput`
- **真 Unicode 输入**：`KEYEVENTF_UNICODE` 逐码元注入，中文、emoji 直接打，不依赖输入法
- **多显示器 + DPI 缩放安全**：启动时设 `PER_MONITOR_DPI_AWARE`，坐标系是虚拟屏物理像素（支持负坐标），截图和点击一一对应
- **逐命令 JSON 输出**：方便 agent 解析

## 安装

需要 Windows 10+ 和 Python ≥ 3.9。

```sh
git clone https://github.com/unistar-ai/desktop-control.git desktop-control
cd desktop-control
python -m pip install .
```

安装后提供 `desktop-control` 和 `desktop-control-mcp` 两个命令。只想直接运行脚本时，也可以 `pip install -r requirements.txt` 后执行 `python desktop.py`。

## 命令行用法

```sh
desktop-control find --title QQ                         # 列出标题、HWND 和全局矩形
desktop-control shot --hwnd 264558 --out shot.png       # 精确截取一个窗口；省略窗口则截全屏
desktop-control shot --title QQ --method screen         # 截取窗口当前在屏幕上的区域
desktop-control focus --hwnd 264558                     # 恢复并置顶，且验证前台结果
desktop-control move 640 360 --if-idle 2
desktop-control click 640 360 [--button right] [--double] [--restore] [--if-idle 2]
desktop-control click 640 360 --method message --hwnd 264558  # 后台点击；QQ 等 D3D 自绘程序不支持
desktop-control scroll -3 --x 640 --y 360 [--restore] [--if-idle 2]
desktop-control type "你好，世界" --if-idle 2            # 全 Unicode
desktop-control key "ctrl+c" --if-idle 2                 # ctrl/alt/shift/win + 按键
desktop-control idle                                    # 用户多久没碰键鼠（秒）
```

标题支持子串和 `--exact`，但匹配到多个窗口会报错，必须用 `--hwnd` 明确目标。X/Y 坐标必须成对提供。

每条命令 stdout 输出一个 JSON 对象；失败时输出 `{"error": "..."}` 且退出码为 1。截图结果包含全局 `rect`，图片 `(0,0)` 对应 `(rect.left, rect.top)`，因此负坐标副屏也能正确换算。

`auto` 优先尝试 PrintWindow。若结果含 `"fallback": true`，说明实际得到的是屏幕区域截图，可能拍到遮挡窗口，应先置顶目标再检查，不能直接据此操作。PrintWindow 并非对所有 D3D/自绘程序有效。

## 作为 agent skill

仓库提供 `skills/desktop-control/SKILL.md`。先执行上面的 `pip install .`，再把该目录复制或链接到 agent 的 skill 搜索路径（例如 `~/.kimi-code/skills/desktop-control`）。skill 调用安装好的 `desktop-control`，所以可以独立复制，不依赖仓库相对路径。

## 作为 MCP server

`mcp_desktop.py` 是一个 stdio MCP server，暴露 9 个工具：`screen_shot`、`find_window`、`focus_window`、`mouse_move`、`mouse_click`、`mouse_scroll`、`type_text`、`key_press`、`user_idle`。输入工具支持 `if_idle`，鼠标点击/滚动支持 `restore`，窗口工具支持 `hwnd`。

Kimi Code 的配置（`~/.kimi-code/mcp.json`）：

```json
{
  "mcpServers": {
    "desktop": {
      "command": "desktop-control-mcp",
      "args": []
    }
  }
}
```

其他 MCP 客户端（Claude Desktop 等）同理：stdio 类型，command 指向安装后的 `desktop-control-mcp`。

典型的 agent 控制循环：

```
find_window → 选定 hwnd → focus_window(hwnd) → screen_shot(hwnd) → 模型看图、按 rect 换算坐标 → mouse_click / type_text
```

## 安全须知

这个工具赋予调用方**完整的鼠标键盘控制权**，请务必：

- 在 agent 的权限系统里把 `mouse_*` / `type_text` / `key_press` 保留为**每次审批**，只给 `screen_shot` / `find_window` 这类只读工具开自动放行
- 不要在无人值守 + 全自动模式下跑，尤其是在游戏、支付、聊天窗口前台时
- 截图会包含屏幕上的一切内容，注意隐私

## License

MIT
