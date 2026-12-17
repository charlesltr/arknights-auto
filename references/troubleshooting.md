# 常见故障与避坑手册（Troubleshooting）

以下条目均提炼自真实多轮《明日方舟》自动化排障记录，遇到对应症状时可直接按方案处理。

---

| 编号 | 症状 / 报错 | 根因 | 标准解决方案 |
| :--- | :--- | :--- | :--- |
| 1 | **点击关卡无反应，或点开错误的关卡** | ① 肉眼估算坐标偏差几十像素；② 打开某个关卡抽屉时地图会自动横向平移，导致之前记录的坐标全部失效 | 每次点下一关前，先点击空白处关闭当前抽屉，重新截图并用 `scripts/adb_vision.py detect-stages` 重新检测坐标 |
| 2 | **OpenCV 在 EX 地图检测不到白框，或在普通地图把云朵当成关卡** | ① EX 关背景较暗，关卡标签灰度仅 210–234，用 `> 235` 会返回空；② 白亮云朵面积填充率低但灰度也 > 235 | 暗色 EX 图使用 `--mode dark`（`gray > 210`）；两类模式均已内置 `area / (w*h) > 0.70–0.72` 填充率与长宽比例过滤 |
| 3 | **`maa-cli copilot --raid raid` 打的还是普通模式** | 活动特型 UI 的 `突袭模式` 按钮位置/样式变化，MAA 内置 `ChangeToRaidDifficulty` ROI 未识别到开关 | 跑突袭前**必须**由 ADB 先点选 `突袭模式`，截图用 `read_file` 亲眼确认右下角变为红色 **`开始突袭`** 后再执行 `--raid raid` |
| 4 | **`maa-cli fight` 退出码为 `0` 且显示 `Fight Completed`，但关卡其实翻车了** | 代理指挥漏怪失败时，MAA 仍正常结算返回，仅在日志记录 `Drops: 理智 × N` | **严禁只看 exit code 0**！每次 `fight` 后运行 `scripts/parse_maa_log.py`，检查 `sanity_refunded` 与 `sanity_delta`；一旦退还理智，立刻改用 `copilot` 补打 |
| 5 | **`maa-cli fight` 在 EX 关打印 `[ERROR] TheEX` 与 `Fight _INVALID_`** | MAA 识别复刻/特殊 EX 关卡结算界面时的已知良性告警，不影响真实通关 | `parse_maa_log.py` 已将其归类为 `benign_warnings`；以 `Drops`（无退还理智）、理智扣减及截图星数为准 |
| 6 | **凌晨 04:00 跨日刷新打断战斗（`Copilot Error`）** | 每日 04:00 服务器触发 `数据已更新，即将进行同步`，弹窗打断 `MissionStart` 或吃药 | 确认同步弹窗 -> 等待 8s -> 依次点掉每日补给、签到、公告弹窗 -> 重新导航回活动关卡面板再重试 |
| 7 | **结算退回地图后立刻点下一关被吞输入** | 退出结算后地图存在入场过渡动画，等待 4–5 秒仍未完全就绪 | 普通关点掉首通弹窗 `(1650,520)` 后等 `2s` 再点 `(400,500)`；突袭只点 `(400,500)`；**退出结算后统一等待 `7s`** 再操作下一关 |
| 8 | **保全 `快捷编队` 滑动选人经常点歪、误选中前面或后面的干员** | `400ms` 快速 `swipe` 会引发列表惯性滑行，静置 `1s` 后仍在微动 | 使用 `adb_vision.py swipe` 默认的 **`800ms` 慢速拖拽 + `1.5s` 静置**，并在点击后观察上方计数确认没选错 |
| 9 | **Windows PowerShell `adb exec-out screencap -p > out.png` 截图损坏打不开** | PowerShell 管道会对二进制流做编码/换行符改写 | **禁止直接重定向 `exec-out`**，改用 `adb_vision.py screencap`（内部走 `adb shell screencap -p /sdcard/...` + `adb pull`） |
| 10 | **PowerShell 内联 Python 脚本报引号/反斜杠 `SyntaxError`** | 双引号下嵌套转义，或 Python `< 3.12` 的 f-string 不允许包含反斜杠 | 优先直接调用 `scripts/*.py`；若必须内联执行，使用 PowerShell 单引号 Here-String `@' ... '@` |
| 11 | **MuMu 冷启动立即掉线，或 `MuMuManager launch` 没反应** | ① 未先启动 `MuMuNxMain.exe` 时 `MuMuManager` 会空返回 0；② 普通终端命令退出时进程树清理会顺手杀掉子进程模拟器 | 使用带 `IsDaemon: true` 的后台方式先起 `MuMuNxMain.exe`，等 `5s` 再调用 `MuMuManager control -v 0 launch`；等待直到 `info -v 0` 显示 `is_android_started: true` |
| 12 | **运行途中宿主服务重启导致后台任务和模拟器消失** | 宿主进程重启或崩溃回收了后台任务 | 重启模拟器与 ADB 后，**先打开游戏现场核对实际进度**（例如 SSS `6/6` 可能在重启前已结算上传服务器），再决定是否需要重跑，避免白白重复消耗理智 |
| 13 | **Windows 上 `git clone` GitHub 报 `OpenSSL SSL_connect: SSL_ERROR_SYSCALL`** | 系统代理/TLS 与 Git 自带 OpenSSL 握手冲突 | 加上 `-c http.sslBackend=schannel`：`git -c http.sslBackend=schannel clone ...` |
