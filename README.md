# arknights-auto

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Agent Skills](https://img.shields.io/badge/Agent_Skills-Compatible-7C3AED)](./SKILL.md)
[![MAA CLI](https://img.shields.io/badge/MAA-maa--cli_0.7.x-0EA5E9)](https://github.com/MaaAssistantArknights/maa-cli)
[![CI](https://github.com/charlesltr/arknights-auto/actions/workflows/ci.yml/badge.svg)](https://github.com/charlesltr/arknights-auto/actions/workflows/ci.yml)

**面向 AI Coding / Desktop Agent 的可跨机迁移《明日方舟》全流程自动化 Skill。**  
*A portable, zero-hardcoding Agent Skill for Arknights automation — dailies, scheduled farming, event S/EX/Challenge stages, rerun missions, and Stationary Security Service (SSS) via `maa-cli`, PRTS Plus, ADB/OpenCV, and optional `MaaMCP`.*

---

## 核心特性（4 大剧本）

| 路由 | 适用场景 | 关键能力 | 执行手册 |
| :--- | :--- | :--- | :--- |
| **Route A** | **活动普通 / EX / S 关与突袭** | PRTS Plus 作业检索、练度表匹配、安全填充编队（不改受保护干员技能模组）、手动点选并视觉确认红色“开始突袭”、OpenCV 关卡框定位与 3 星双检 | [`references/workflows.md#playbook-a`](./references/workflows.md#playbook-a) |
| **Route B** | **复刻活动清任务 / 刷光理智** | 零理智全局侦察（检查奖励是否含药/代理是否锁定）、`fight` 与 `copilot` 双引擎路由、**静默理智退还检测**（不盲信 exit code `0`）、独立核对普通/突袭 EX-8 任务旗标 | [`references/workflows.md#playbook-b`](./references/workflows.md#playbook-b) |
| **Route C** | **保全派驻（SSS）** | `--sss` 专用 `document=` 查询、`ssscopilot --dry-run` 校验、导能元件/8 职业战术装备 A/B/20 人快捷编队配置（`800ms` 慢滑防漂移、禁黑名单与一次开关技能） | [`references/workflows.md#playbook-c`](./references/workflows.md#playbook-c) |
| **Route D** | **每日日常 / 定时无人值守长草** | `activity` 查今日开放关、`StartUp → Recruit → Infrast → Mall → [Annihilation] → Fight → Award` 编排、临期理智药分离控制、守护 Cron 定时与对账汇报、肉鸽/悖论模拟速查 | [`references/daily-routine.md#playbook-d`](./references/daily-routine.md#playbook-d) |

---

## 多模拟器支持与新机自动准备

在任何新电脑上首次触发本 Skill 时，Agent 会先运行只读探测脚本 [`scripts/env_check.py`](./scripts/env_check.py)，**若检测到缺失必需或可选依赖，会先暂停游戏操作、向用户展示缺失清单并征询授权，确认后再代为安装与配置**：

- **支持多款模拟器与设备**：
  - **MuMu（v5 / 12 / 6）**（含 Windows 守护进程冷启动与进程树防杀策略）
  - **雷电（LDPlayer 4 / 5 / 9）**
  - **蓝叠（BlueStacks 5 / 10，自动解析 `bluestacks.conf` 动态 ADB 端口）**
  - **夜神（Nox / `nox_adb.exe`）**
  - **逍遥（MEmu）**
  - **Windows Subsystem for Android（WSA，自动推荐 `touch_mode = "adb"`）**
  - **macOS PlayCover（`preset = "PlayCover"`）** 与 **安卓真机（USB / 无线调试）**
- **依赖分级**：
  - **必需**：`Python 3.9+`、`maa-cli`（含 `MaaCore` 与 `MaaResource`）、安卓模拟器/真机（ADB）。
  - **可选**：`opencv-python + numpy`（用于 `adb_vision.py` 自动识别关卡框与按钮）、`MaaMCP`（默认轻量 `maa-cli + ADB + 视觉` 方案无需配置 MCP 即可运行）。

详细环境配置与排障见 [`references/setup-and-connection.md`](./references/setup-and-connection.md) 与 [`references/troubleshooting.md`](./references/troubleshooting.md)。

---

## 快速安装与迁移

将本仓库克隆（或直接下载复制）到你的 Agent 对应 Skill 发现目录即可，无需修改任何代码路径：

```bash
# Antigravity（全局）
git clone https://github.com/charlesltr/arknights-auto.git ~/.gemini/config/skills/arknights-auto

# Antigravity（当前项目级）
git clone https://github.com/charlesltr/arknights-auto.git .agents/skills/arknights-auto

# Claude Code
git clone https://github.com/charlesltr/arknights-auto.git ~/.claude/skills/arknights-auto

# Codex / Cursor / 通用 Agent Skills
git clone https://github.com/charlesltr/arknights-auto.git ~/.agents/skills/arknights-auto
```

> **Windows 提示**：若 `git clone` 遇到 `OpenSSL SSL_connect: SSL_ERROR_SYSCALL`，可加上 `-c http.sslBackend=schannel`：
> ```powershell
> git -c http.sslBackend=schannel clone https://github.com/charlesltr/arknights-auto.git "$HOME\.gemini\config\skills\arknights-auto"
> ```

---

## 目录结构

```text
arknights-auto/
├── SKILL.md                          # Agent 主指令入口、前置确认、五条铁律与路由表
├── README.md                         # 项目说明、安装方式与脚本速查
├── LICENSE                           # MIT 开源许可证
├── CONTRIBUTING.md                   # 贡献指南与 PR 校验要求
├── SECURITY.md                       # 安全护栏说明与漏洞反馈
├── CHANGELOG.md                      # 版本变更记录
├── .github/workflows/ci.yml          # 跨平台 CI（语法、纯标准库单测、链接与可移植性检查）
├── scripts/
│   ├── env_check.py                  # 环境/多模拟器/ADB/MaaMCP 自检与 default.toml 生成
│   ├── daily_task.py                 # maa-cli 日常 tasks/*.toml 生成、干跑校验与开放关卡查询
│   ├── prts_copilot.py               # 关卡 ID 解析、PRTS Plus 检索、练度表匹配与作业安全适配
│   ├── adb_vision.py                 # 无损截图、按分辨率缩放 tap/swipe 与 OpenCV UI 检测
│   └── parse_maa_log.py              # 解析 fight / copilot / sss / daily 日志（防静默失败）
└── references/
    ├── daily-routine.md              # Playbook D：每日日常、定时长草、肉鸽与悖论模拟
    ├── setup-and-connection.md       # 多模拟器矩阵、缺失依赖自动准备、冷启动与 APK 更新
    ├── prts-copilot-guide.md         # PRTS Plus API 规则、练度表筛选与作业适配安全规范
    ├── workflows.md                  # Playbook A / B / C 完整分步执行剧本
    └── troubleshooting.md            # 13 类高频实战故障与避坑速查
```

---

## 自带脚本速查（纯 Python 标准库为主）

除 `adb_vision.py` 的 OpenCV 图像检测子命令外，其余全部脚本仅依赖 Python 3.9+ 标准库：

```bash
# 1. 环境与设备就绪自检（含缺失项提示与 default.toml 模板生成）
python scripts/env_check.py
python scripts/env_check.py --print-profile

# 2. 查询当日开放关卡、生成并干跑校验日常任务
python scripts/daily_task.py activity Official
python scripts/daily_task.py generate --install --name daily --client Official --stage "1-7" --expiring-medicine 48
python scripts/daily_task.py validate --task daily

# 3. 检索 PRTS Plus 作业、按练度表过滤并安全适配
python scripts/prts_copilot.py stages "OS-S-"
python scripts/prts_copilot.py search act46side_s01 --roster roster.xlsx --only-owned
python scripts/prts_copilot.py adapt --id 75445 --stage-id act46side_s01 --difficulty 1 --protected "黍" --fillers "黍,望,重岳,余" --output copilot.json

# 4. ADB 无损截图、按比例操作与 OpenCV 检测
python scripts/adb_vision.py screencap --out tmp/screen.png
python scripts/adb_vision.py detect-stages --image tmp/screen.png --mode bright

# 5. 解析 maa-cli 日志（识别代理翻车退还理智与多任务状态）
python scripts/parse_maa_log.py --log logs/daily.log --mode daily
```

---

## 安全与资源护栏

1. **至纯源石硬锁**：日常与刷图默认强制 `stone = 0`；未获明确授权绝不碎石或消耗常驻理智药，无人值守定时遇到未授权操作一律跳过并记入汇报。
2. **公开作业动作白名单**：`prts_copilot.py adapt` 仅放行战斗与交互动作（`Deploy`、`Retreat`、`Skill`、`SkillDaemon`、`Click`、`Swipe` 等），**直接拦截含 `Command` 等外部命令字段的作业**。
3. **不盲信退出码 `0`**：`parse_maa_log.py` 会检查 `Drops: 理智 × N` 退还、`Copilot Error` 与理智前后差值，并强制要求在结算界面视觉核对星数。
4. **隐私隔离**：仓库不包含任何个人用户名、本机绝对路径、练度表或设备序列号。

---

## 触发示例

安装后，直接向你的 Agent 发送自然语言指令即可：

- “帮我检查一下电脑上的明日方舟自动化环境，缺少什么帮我准备一下。”
- “把今天的明日方舟日常（基建、公招、信用商店、刷光理智和领取奖励）清一下，绝对不要碎石，只消耗 48 小时内过期的理智药。”
- “每天 04:40 和 16:40 帮我定时自动跑一次明日方舟日常，跑完给我对账简报。”
- “连接模拟器，读取我的干员练度表，在 PRTS Plus 找作业打通当前活动的 EX 关和突袭（不要碎石，不要改指定干员的技能模组）。”
- “清空本次复刻活动的任务，直到自然理智耗尽为止，绝对不要吃药或碎石。”
- “帮我打通保全派驻指定园区，先在 PRTS Plus 帮我筛选不需要助战的作业。”

---

## 致谢与参考

本项目受以下开源项目与社区工具启发，在此一并致谢：
- [MaaAssistantArknights](https://github.com/MaaAssistantArknights/MaaAssistantArknights) & [maa-cli](https://github.com/MaaAssistantArknights/maa-cli)
- [MaaXYZ/MaaMCP](https://github.com/MaaXYZ/MaaMCP) & [PRTS Plus](https://prts.maa.plus/)
- [mansicer/MaaPilot](https://github.com/mansicer/MaaPilot)
- [trueRISCOacnt/maa-dsh-skill](https://github.com/trueRISCOacnt/maa-dsh-skill)
- [EagleRanger/maa-arknights-ai-automation](https://github.com/EagleRanger/maa-arknights-ai-automation)
- [Ichigo0820/maa-arknights-mcp](https://github.com/Ichigo0820/maa-arknights-mcp)

---

## 免责声明

- 本项目为非官方开源社区工具，仅通过标准化 `SKILL.md` 规范编排公开自动化工具，与鹰角网络（Hypergryph）、Yostar 或 Bilibili 无任何官方关联。
- 使用游戏自动化工具请自行评估并遵守相关游戏服务条款，因个人配置或违规使用带来的风险由使用者自行承担。

---

## 参与贡献与许可证

- 贡献规范请参阅 [CONTRIBUTING.md](./CONTRIBUTING.md)，安全披露请参阅 [SECURITY.md](./SECURITY.md)，版本记录请参阅 [CHANGELOG.md](./CHANGELOG.md)。
- 本项目基于 [MIT License](./LICENSE) 开源。
