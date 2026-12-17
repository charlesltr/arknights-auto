# 环境搭建、模拟器冷启动与连接指南

本文档说明如何在任意用户的电脑（Windows / macOS / Linux）上从零配置《明日方舟》自动化环境，并处理模拟器冷启动、客户端强更与 MaaMCP 协同等常见细节。

---

## 1. 两种控制架构对比

| 架构 | 依赖组件 | 优点 | 适用场景 |
| :--- | :--- | :--- | :--- |
| **Stack A（推荐，轻量通用）** | `maa-cli` + `adb` + Agent 视觉读图（`read_file`） + [`../scripts/adb_vision.py`](../scripts/adb_vision.py) | 零 MCP 配置，跨任何支持终端与读图的 Agent 直接可用 | 绝大部分活动推图、突袭、复刻清任务、保全派驻 |
| **Stack B（MCP 增强）** | `MaaMCP`（`MaaXYZ/MaaMCP`）+ `maa-cli` | 提供原生 OCR 降 token 消耗、多设备控制与后台流水线监控 | 需要高频文本识别或不想手写 OpenCV/ADB 命令时 |

> **不要混用坐标系**：`MaaMCP` 默认将截图短边缩放到 `720`（即 720p 坐标系），而原生 `adb` 与 `adb_vision.py` 使用设备真实横屏分辨率（常见 `1920x1080`）。若混用两套工具，务必注意坐标换算或用 `--ref 1280x720` 明确标定。

---

## 2. 安装与配置 `maa-cli`

### 2.1 安装二进制
- **Windows（推荐 WinGet）**：
  ```powershell
  winget install MaaAssistantArknights.maa-cli
  ```
  > **注意**：WinGet 安装后的可执行文件名是 **`maa-cli.exe`**（位于 `%LOCALAPPDATA%\Microsoft\WinGet\Packages\*maa-cli*\`），而非 `maa.exe`。可用 `scripts/env_check.py` 自动探测。
- **macOS / Linux**：从 [MaaAssistantArknights/maa-cli Releases](https://github.com/MaaAssistantArknights/maa-cli/releases) 下载对应平台包，或使用包管理器（`brew install maa-cli` / `cargo install maa-cli`）安装。

### 2.2 下载核心库与更新活动资源
首次安装后必须下载 `MaaCore` 与 `MaaResource`：
```bash
maa-cli install -v
```
每次开启新活动（如 SideStory S 关、EX 关、新保全派驻）前，先拉取最新关卡坐标与模板资源：
```bash
maa-cli update -v
maa-cli hot-update -v
```

> **常见坑**：不要随意设置 `MAA_DATA_DIR` 指向旧版 GUI 版 MAA 的安装目录——`maa-cli` 要求 `<data_dir>/lib/MaaCore.dll`（或 `.dylib`/`.so`）与 `MaaResource` 目录结构完全匹配，否则 `maa-cli version` 会直接报错退出。

### 2.3 配置 Profile（`default.toml`）
可直接让探测脚本根据本机检测到的模拟器自动生成配置模板：
```bash
python scripts/env_check.py --print-profile
```
通过 `maa-cli dir config` 查看配置目录，将生成的配置保存到 `<config_dir>/profiles/default.toml`（示例结构）：
```toml
[connection]
preset = "ADB"
adb_path = "<PATH_TO_EMULATOR_ADB>"   # 如 MuMu/雷电/蓝叠/夜神自带 adb
address = "127.0.0.1:16384"           # 按 env_check.py 探测到的实际地址填写
config = "General"

[instance_options]
touch_mode = "MaaTouch"               # WSA 需改为 "adb"
```

---

## 3. （可选）安装与配置 `MaaMCP`

如果用户需要使用 MCP 桌面/安卓控制能力，可按以下方式部署 [MaaXYZ/MaaMCP](https://github.com/MaaXYZ/MaaMCP)：

1. **选择 Python 3.10–3.12**（推荐 `3.11`，确保 `maafw` 与 `opencv-python` 二进制 wheel 兼容，避免在未适配的新版 Python 3.14 上编译失败）：
   ```powershell
   # Windows 若遇到 Git OpenSSL SSL_ERROR_SYSCALL，强制改用 schannel TLS 后端：
   git -c http.sslBackend=schannel clone https://github.com/MaaXYZ/MaaMCP.git <install_dir>/MaaMCP
   cd <install_dir>/MaaMCP
   py -3.11 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install --upgrade pip
   .\.venv\Scripts\python.exe -m pip install -e .
   ```
   也可使用 `uvx maa-mcp` 或 `pip install maa-mcp`。
2. **注册到 MCP 客户端**（如 `~/.gemini/config/mcp_config.json`）：
   ```json
   {
     "mcpServers": {
       "MaaMCP": {
         "command": "<install_dir>/MaaMCP/.venv/Scripts/maa-mcp.exe"
       }
     }
   }
   ```
3. **MaaMCP 使用约定**：
   - **模拟器必须走 ADB 连接**（`find_adb_device_list` → `connect_adb_device`）；严禁用 `connect_window` 连接模拟器窗口，否则截图必然黑屏。
   - 优先调用 `ocr()` 识别文字（极省 token），仅在需要看星级图标、选关背景、按钮状态或连续操作卡住时才调用 `screencap()` + `read_file`。
   - 调用 `run_pipeline()` 后，任务结束或切换任务前**必须**调用 `stop_pipeline(controller_id)` 释放后台子进程。

> **关于 `TURLEing/Maa-Agent`**：如果当前 Agent 已具备终端执行 `maa-cli` + `adb` 以及图片视觉读图（`read_file`）能力，通常**无需**额外安装 `Maa-Agent`（且其早期版本的关卡正则可能不兼容 `OS-S-1` 等双连字符代号）。

---

## 4. 多模拟器与真机适配矩阵（Emulator & Device Matrix）

`scripts/env_check.py` 会自动扫描以下主流模拟器并输出 `candidate_adb_addresses` 与自带 `adb` 路径；若遇到未开启 ADB 调试或未启动的情况，按对应行引导用户或启动：

| 模拟器 / 设备 | 默认 ADB 地址 | 自带 ADB 文件 | 模拟器设置前提 & 冷启动方式 | `default.toml` 推荐设置 |
| :--- | :--- | :--- | :--- | :--- |
| **MuMu（v5 / 12 / 6）** | `127.0.0.1:16384`（旧版 `7555`） | `nx_main/adb.exe` 或 `shell/adb.exe` | 设置中开启 ADB 调试；Windows 冷启动需先启 `MuMuNxMain.exe` 再 `MuMuManager control -v 0 launch`（见 4.2） | `preset="ADB"`, `touch_mode="MaaTouch"` |
| **雷电（LDPlayer 4/5/9）** | `emulator-5554` 或 `127.0.0.1:5555` | `adb.exe` | 模拟器设置 -> 其他设置 -> 开启 **ADB 调试（本地连接）**；CLI 启动：`ldconsole.exe launch --index 0` | `preset="ADB"`, `touch_mode="MaaTouch"` |
| **蓝叠（BlueStacks 5/10）** | 动态端口（读取 `bluestacks.conf` 中 `adb_port`） | `HD-Adb.exe` | 设置 -> 高级 -> 开启 **Android 调试桥 (ADB)**；启动：`HD-Player.exe --instance Pie64` | `preset="ADB"`, `touch_mode="MaaTouch"` |
| **夜神（Nox）** | `127.0.0.1:62001` | `nox_adb.exe` | 系统设置 -> 手机版/开启 Root 或 ADB；启动：`NoxConsole.exe launch -index:0` | `preset="ADB"`, `touch_mode="MaaTouch"` |
| **逍遥（MEmu）** | `127.0.0.1:21503` | `adb.exe` | 设置 -> 开启 ADB；启动：`MEmuConsole.exe MEmu` | `preset="ADB"`, `touch_mode="MaaTouch"` |
| **WSA（Win11 安卓子系统）** | `127.0.0.1:58526` | 系统 `adb` | 在 WSA 设置中开启**开发人员模式**并启动 WSA 服务 | `preset="ADB"`, **`touch_mode="adb"`** |
| **macOS PlayCover** | `127.0.0.1:1717`（MaaTools） | 无需 ADB | 在 PlayCover 中启用 MaaTools 并允许本地连接 | **`preset="PlayCover"`** |
| **安卓真机（USB / 无线）** | 设备序列号或 `<ip>:<port>` | 系统 `adb` | 手机开启“开发者选项 -> USB 调试”（小米/OPPO 需额外开启“USB 调试（安全设置）”） | `preset="ADB"`, `touch_mode="MaaTouch"` |

### 4.1 避开 ADB Server 版本冲突
不同模拟器常自带定制 `adb`。**优先使用正在运行的模拟器安装目录自带的 `adb`**，并在连接前显式执行：
```bash
<emulator_adb> connect <address>
<emulator_adb> -s <address> get-state
```

### 4.2 Windows MuMu v5+ 冷启动两个关键坑
1. **`MuMuManager.exe control -v 0 launch` 静默无效**：若主进程 `MuMuNxMain.exe` 尚未启动，`MuMuManager` 会返回 `{"errcode": 0}` 但实际上不会拉起模拟器。
2. **非守护进程退出被杀**：在普通 `run_command` 中启动模拟器，命令结束时进程树清理会把 `MuMuNxMain` / `MuMuNxDevice` 一并杀掉。

**正确启动方式**（在 `run_command` 中设置 `IsDaemon: true`, `WaitMsBeforeAsync: 500`）：
```powershell
Start-Process "<MUMU_DIR>\MuMuNxMain.exe"
Start-Sleep -Seconds 5
& "<MUMU_DIR>\MuMuManager.exe" control -v 0 launch
Wait-Process -Name MuMuNxMain -ErrorAction SilentlyContinue
```
随后使用系统 `schedule` 等待 20–30 秒（不要用 shell `sleep` 死等），再轮询 `MuMuManager.exe info -v 0` 直到同时满足 `"is_android_started": true` 和 `"player_state": "start_finished"`，最后 `adb connect`。

---

## 5. 缺失依赖按需自动准备手册（Guided Provisioning）

当 `python scripts/env_check.py` 返回 `readiness.status == "needs_setup"` 或缺少用户请求的可选依赖时，**先向用户展示缺失项并征得同意**，随后按以下映射逐项准备并在完成后重新运行 `env_check.py` 验证：

| `missing_*` ID | 类型 | 自动准备命令 / 引导步骤 |
| :--- | :--- | :--- |
| **`maa_cli`** | 必需 | **Windows**：`winget install MaaAssistantArknights.maa-cli`（若无 winget 且有 scoop：`scoop install maa-cli`，或引导下载 GitHub Release 解压到 PATH）。<br>**macOS**：`brew install maa-cli`（或下载 Release）。<br>**Linux**：下载 [GitHub Releases](https://github.com/MaaAssistantArknights/maa-cli/releases) 压缩包放到 `~/.local/bin/maa-cli` 并 `chmod +x`。 |
| **`maa_core_resources`** | 必需 | 执行 `maa-cli install -v` 下载 `MaaCore` 与 `MaaResource`（耗时约 1–3 分钟）。 |
| **`maa_profile`** | 必需 | 执行 `python scripts/env_check.py --print-profile` 获取模板，写入 `$(maa-cli dir config)/profiles/default.toml`。 |
| **`adb` / `emulator_not_connected`** | 必需 | 若本机已装模拟器但未运行，按第 4 节冷启动并 `adb connect`；若仍提示离线，请用户在模拟器设置中确认已开启 **ADB 调试**。 |
| **`emulator_or_device`** | 必需 | 本机未检测到任何模拟器或真机时，向用户推荐安装 MuMu / 雷电 / 蓝叠等模拟器（或通过 USB 连接手机开启调试），等待用户安装后继续。 |
| **`opencv_numpy`** | 可选 | 若用户需要用 `adb_vision.py detect-*` 自动识图，征得同意后执行 `pip install opencv-python numpy`（建议使用虚拟环境，避免污染系统 Python）。 |
| **`maa_mcp`** | 可选 | 仅当用户明确想用 `MaaMCP`（Stack B）时才安装：优先使用 `uvx maa-mcp` 或参考第 3 节搭建 Python 3.11 `.venv` 并写入对应客户端配置文件（Antigravity：`~/.gemini/config/mcp_config.json`；Cursor：`~/.cursor/mcp.json`；Claude Code：`~/.claude.json`）。**写入后必须提醒用户重载 MCP 或重开新会话才能激活工具。** |

---

## 6. 启动游戏与处理客户端强更

### 5.1 启动命令
按账号区服传入对应客户端类型（常见：`Official` 官服、`Bilibili` B服、`YoStarEN`、`YoStarJP`、`YoStarKR`）：
```bash
maa-cli startup <ClientType> -a <adb_serial> --batch -v --log-file="<log_path>"
```

### 5.2 客户端版本过时（`GameOffline`）处理
若日志出现 `GameOffline` 或游戏弹出“当前客户端版本已过时”：
1. 查看当前已安装包名与版本：
   ```bash
   adb -s <serial> shell dumpsys package com.hypergryph.arknights.bilibili | grep -E "versionName|versionCode"
   ```
   （官服包名通常为 `com.hypergryph.arknights`。）
2. 从官方渠道获取最新 APK（例如 B 服可通过 Bilibili 游戏中心公开接口 `https://line1-h5-pc-api.biligame.com/game/detail/gameinfo?game_base_id=101772` 读取 `android_download_link`），下载到本地临时目录后**覆盖安装保留登录态**：
   ```bash
   adb -s <serial> install -r "<path_to_latest.apk>"
   ```
3. 重新执行 `maa-cli startup <ClientType>` 完成热更并进入主界面。

---

## 7. 任务结束清理

仅在用户要求退出或清理后台进程时执行：
- 停止残留 `maa-cli` 进程。
- 可选关闭 ADB daemon：`adb kill-server`（若用户还要继续使用模拟器，请勿关闭模拟器本身）。
