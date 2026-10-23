# pc-tools

**English**: Minimal Windows desktop control for AI agents — screenshot, window find/focus, mouse (move/click/scroll) and full-Unicode keyboard input (Chinese included), exposed both as a CLI and as an MCP (Model Context Protocol) server. Zero dependencies beyond Pillow; mouse/keyboard go through Win32 `SendInput` via `ctypes`. See below for full documentation (Chinese).

给 AI agent 当"手和眼睛"的 Windows 桌面控制小工具：**截图、窗口查找/置顶、鼠标（移动/点击/滚轮）、键盘（全 Unicode，直接打中文）**。

两种用法：命令行脚本（什么 agent 都能通过 shell 调用），或者 MCP server（Kimi Code / Claude Desktop 等 MCP 客户端原生挂载）。

## 特点

- **几乎零依赖**：只有截图需要 Pillow；鼠标键盘是纯 `ctypes` 调 Win32 `SendInput`
- **真 Unicode 输入**：`KEYEVENTF_UNICODE` 逐码元注入，中文、emoji 直接打，不依赖输入法
- **多显示器 + DPI 缩放安全**：启动时设 `PER_MONITOR_DPI_AWARE`，坐标系是虚拟屏物理像素（支持负坐标），截图和点击一一对应
- **逐命令 JSON 输出**：方便 agent 解析

## 环境要求

- Windows 10+
- Python ≥ 3.9
- `pip install -r requirements.txt`（只有 Pillow）

## 命令行用法

```sh
python desktop.py shot [--title QQ] [--out shot.png]   # 截全屏，或按窗口标题截取
                                                       # 窗口被挡住也能截到真实内容（PrintWindow）；
                                                       # --method screen 退化为截屏幕区域
python desktop.py find [--title QQ]                    # 列出窗口标题和矩形
python desktop.py focus --title QQ                     # 把窗口带到前台
python desktop.py move 640 360
python desktop.py click 640 360 [--button right] [--double] [--restore] [--if-idle 2]
python desktop.py click 640 360 --method message --title QQ   # 不动用户光标的后台点击（对 D3D 自绘程序如 QQ 无效）
python desktop.py scroll -3 [--x 640 --y 360]          # 正数向上滚，负数向下
python desktop.py type "你好，世界"                      # 全 Unicode
python desktop.py key "ctrl+c"                         # 组合键：ctrl/alt/shift/win + 按键
python desktop.py idle                                 # 用户多久没碰键鼠（秒）
```

每条命令 stdout 输出一个 JSON 对象；失败时输出 `{"error": "..."}` 且退出码为 1。

也可以 `pip install .`，然后用 `pctools-desktop` / `pctools-mcp` 两个入口命令。

## 作为 MCP server

`mcp_desktop.py` 是一个 stdio MCP server，暴露 8 个工具：`screen_shot`、`find_window`、`focus_window`、`mouse_move`、`mouse_click`、`mouse_scroll`、`type_text`、`key_press`。

Kimi Code 的配置（`~/.kimi-code/mcp.json`）：

```json
{
  "mcpServers": {
    "desktop": {
      "command": "python",
      "args": ["D:\\path\\to\\pc-tools\\mcp_desktop.py"]
    }
  }
}
```

其他 MCP 客户端（Claude Desktop 等）同理：stdio 类型，command 指向你的 Python，args 指向 `mcp_desktop.py`。

典型的 agent 控制循环：

```
focus_window("QQ") → screen_shot(title="QQ") → 模型看图、给出坐标 → mouse_click / type_text
```

## 安全须知

这个工具赋予调用方**完整的鼠标键盘控制权**，请务必：

- 在 agent 的权限系统里把 `mouse_*` / `type_text` / `key_press` 保留为**每次审批**，只给 `screen_shot` / `find_window` 这类只读工具开自动放行
- 不要在无人值守 + 全自动模式下跑，尤其是在游戏、支付、聊天窗口前台时
- 截图会包含屏幕上的一切内容，注意隐私

## License

MIT
