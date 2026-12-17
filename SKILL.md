---
name: arknights-auto
description: >-
  Automates Arknights (明日方舟) daily routines (基建换班/公招/信用商店/剿灭/奖励领取/定时长草),
  event S/EX/Challenge (突袭) stages, rerun event farming, Stationary Security Service (保全派驻 / SSS),
  Integrated Strategies (肉鸽), and Paradox Simulation using maa-cli, ADB, OpenCV/Vision inspection,
  PRTS Plus copilots, and optional MaaMCP. Use whenever the user asks to run Arknights dailies or
  scheduled farming, clear event stages or challenge modes, exhaust sanity on rerun events, automate
  SSS zones, search/adapt PRTS Plus copilots against their operator box, or set up maa-cli/MaaMCP.
---

# Arknights Automation (`arknights-auto`)

通用、可跨机迁移的《明日方舟》自动化执行手册，覆盖 **每日日常与定时长草**、**活动普通/EX/S 关与突袭**、**复刻活动清任务/耗尽理智** 及 **保全派驻（SSS）**。默认采用轻量的 `maa-cli + ADB + 视觉读图` 栈（亦兼容可选的 `MaaMCP`）。

---

## 1. 任务启动前必确认清单

在执行任何实际战斗或修改编队前，与用户确认以下未明确的参数（已明确的可直接沿用）：

1. **任务目标**：每日日常/定时长草（基建/公招/信用商店/剿灭/清体）、指定关卡/章节（如全部 EX 关 + 突袭）、复刻活动清任务（至自然理智耗尽），还是保全派驻指定园区。
2. **账号区服**：`Official`（官服）、`Bilibili`（B服）、`YoStarEN` / `YoStarJP` / `YoStarKR`。
3. **干员盒来源**：用户提供的 `.xlsx` / `.csv` / `.json` 练度表、未拥有/未练干员列表，或现场查看；以及是否允许忽略练度限制（`--ignore-requirements`）。
4. **理智消耗策略（严防误操作）**：
   - **至纯源石**：默认**绝对禁止使用**（`--stone 0`），除非用户明确要求碎石。
   - **理智药**：默认不使用（`-m 0`，不加 `--use-sanity-potion`），仅在用户明确授权时启用。
5. **跳过与编队偏好**：是否跳过已通关（或已打突袭）的关卡；是否需要自动填充未满 12 人编队，以及有哪些**受保护干员**（绝不改动其技能与模组）。
6. **活动特殊机制**：是否需要检查活动专属装置（例如特定边际装置/援助装置）。

---

## 2. 五条硬性铁律（Hard Guardrails）

1. **资源安全铁律**：未获明确授权绝不碎石或喝常驻理智药（日常须死守 `stone = 0`、`medicine = 0`，临期药 `expiring_medicine` 按用户授权设置）；无人值守定时遇到未授权消耗或未知弹窗一律**跳过并记入汇报**。任务开始前与结束后均核对**至纯源石**与**理智**基线。
2. **视觉与日志双重校验铁律**：**绝不盲信 `maa-cli` 返回码 `0`**。
   - `maa-cli fight` 失败漏怪仍可能返回 `0`，必须用 [`./scripts/parse_maa_log.py`](./scripts/parse_maa_log.py) 检查是否触发 `Drops: 理智 × N` 退还及理智扣减。
   - `maa-cli copilot` 不会区分 2 星漏怪与 3 星通关，每次结算后必须截图用 `read_file` 亲眼核对星数（亮白色第 4 星 = 突袭已通）。
3. **动态坐标铁律**：绝不肉眼估算地图关卡坐标；打开任意关卡抽屉都会引起地图平移，必须先关抽屉，再用 [`./scripts/adb_vision.py`](./scripts/adb_vision.py)（`detect-stages`）或 OCR 获取实时坐标。截图统一通过 `adb_vision.py screencap`（`/sdcard` + `adb pull`），防止 Windows PowerShell 管道损坏 PNG。
4. **突袭手动切换铁律**：`maa-cli --raid raid` 经常无法识别活动特型界面的突袭开关。跑突袭前**必须**由 ADB 手动点击 `突袭模式` 并截图确认右下角变为红色 **`开始突袭`** 后，再运行 `--raid raid`。
5. **作业安全适配铁律**：公开作业必须经过 [`./scripts/prts_copilot.py`](./scripts/prts_copilot.py) 的 `adapt` 校验动作白名单（禁止 `Command`）；受保护干员须自动从 `groups` 中剔除；填充干员必须使用 `skill: 0, skill_usage: 0` 且不设模组字段。

---

## 3. 标准执行路由

### Step 0：环境自检与缺失依赖引导准备（新机必走）
**切勿假设目标电脑已装好 `maa-cli`、模拟器或 `MaaMCP`！** 按以下 4 步执行：

1. **只读自检**：
   ```bash
   python scripts/env_check.py
   ```
   脚本会自动探测 `maa-cli`、`MaaCore/MaaResource`、`default.toml`、多款模拟器（MuMu / 雷电 / 蓝叠 / 夜神 / 逍遥 / WSA / PlayCover）、ADB 设备、可用包管理器、Python/OpenCV 及 `MaaMCP`。
2. **向用户汇报并征询确认**：
   若 `readiness.status != "ready"`，或用户要求使用可选能力（如 `MaaMCP` / OpenCV 识图）但尚未安装，**先暂停后续游戏操作**，清晰列出：
   - **缺失的必需依赖**（如 `maa-cli`、`MaaCore/MaaResource`、`default.toml`、模拟器未启动/未开启 ADB 调试）；
   - **缺失的可选依赖**（如 `opencv-python + numpy`、`MaaMCP` — 须说明默认轻量栈无需安装 `MaaMCP` 即可完成全部日常与推图）；
   - 询问用户是否由 Agent 立即代为下载/安装/配置；若本机尚未安装任何模拟器或手机未连，则引导用户先安装模拟器或连接真机并开启 ADB 调试。
3. **用户同意后按需准备**：
   严格按 [`./references/setup-and-connection.md`](./references/setup-and-connection.md) 完成对应平台与模拟器的安装、资源拉取（`maa-cli install -v`）、配置生成（可用 `python scripts/env_check.py --print-profile`）以及可选 `MaaMCP` 注册（修改 MCP 配置后须提示用户重载/重启会话以加载新工具）。
4. **复检放行**：重新运行 `python scripts/env_check.py` 确认 `readiness.status == "ready"`（或至少 `maa_cli` + 在线设备就绪），再进入 Step 1。若使用 `MaaMCP`，模拟器必须通过 `find_adb_device_list`（ADB）连接，严禁使用桌面窗口模式。

### Step 1：按任务类型进入对应剧本

| 任务类型 | 关键要点 | 执行文档 |
| :--- | :--- | :--- |
| **Route A：活动普通 / EX / S 关与突袭** | 更新资源 → 匹配干员盒并批量导出主/备作业 → OpenCV 找关 → 普通/突袭分别双检（结算后等 7s） | [`./references/workflows.md#playbook-a`](./references/workflows.md#playbook-a) |
| **Route B：复刻活动清任务 / 刷光理智** | 零理智全局侦察（任务奖励有无理智药？代理是否被锁？）→ 记住突袭 EX-8 不计入普通 EX-8 → `fight` 与 `copilot` 双引擎路由 + 退还校验 → 退出重进领奖 | [`./references/workflows.md#playbook-b`](./references/workflows.md#playbook-b) |
| **Route C：保全派驻（SSS）** | 查询须用 `prts_copilot.py search --sss`（`document=`）→ `--dry-run` 验资源 → 手动配导能元件/8职业装备 A/B/20人编队（`800ms` 慢滑防漂移、禁用黑名单与一次开关技能）→ 长时跑 `ssscopilot` | [`./references/workflows.md#playbook-c`](./references/workflows.md#playbook-c) |
| **Route D：每日日常 / 定时长草** | `daily_task.py activity` 查今日开放关 → `daily_task.py generate` 编排 `StartUp→Recruit→Infrast→Mall→[Annihilation]→Fight→Award` → `validate` 干跑校验 → `maa-cli run` / 守护 Cron 定时 + 对账汇报 | [`./references/daily-routine.md#playbook-d`](./references/daily-routine.md#playbook-d) |

---

## 4. 附带工具与参考索引

### 可执行脚本（`./scripts/`）
- [`./scripts/env_check.py`](./scripts/env_check.py) — 自动探测系统、包管理器、`maa-cli`、`MaaResource`、多款模拟器（MuMu/雷电/蓝叠/夜神/逍遥/WSA/PlayCover）、ADB 设备、`MaaMCP` 与缺失项（`readiness` + `--print-profile`）。
- [`./scripts/daily_task.py`](./scripts/daily_task.py) — 生成与干跑校验 `maa-cli` 日常 `tasks/*.toml`（`generate` / `validate`）及查询当日开放关卡（`activity`）。
- [`./scripts/prts_copilot.py`](./scripts/prts_copilot.py) — 关卡 ID 解析（`stages`）、PRTS Plus 检索与 `.xlsx`/`.csv`/`.json` 干员盒匹配（`search`）、安全适配与编队填充（`adapt`）。
- [`./scripts/adb_vision.py`](./scripts/adb_vision.py) — 无损截图（`screencap`）、按分辨率比例点击/慢滑（`tap` / `swipe`）、OpenCV 关卡框/蓝钮/职业筛选栏检测（`detect-stages` / `detect-blue` / `detect-classbar`）。
- [`./scripts/parse_maa_log.py`](./scripts/parse_maa_log.py) — 解析 `fight` / `copilot` / `sss` / `daily` 多任务日志，精准识别隐性理智退还与真实报错。

### 参考手册（`./references/`）
- [`./references/daily-routine.md`](./references/daily-routine.md) — **Playbook D**：每日日常任务编排、临期药与源石红线、Antigravity/OS 定时长草、肉鸽与悖论模拟速查。
- [`./references/setup-and-connection.md`](./references/setup-and-connection.md) — 多模拟器适配矩阵、缺失依赖按需准备手册、`maa-cli` / `MaaMCP` 配置、模拟器冷启动与 APK 覆盖更新。
- [`./references/prts-copilot-guide.md`](./references/prts-copilot-guide.md) — `overview.json` 关卡映射、PRTS API 坑点、干员盒筛选与 `adapt` 安全规则。
- [`./references/workflows.md`](./references/workflows.md) — Route A / B / C 完整分步剧本。
- [`./references/troubleshooting.md`](./references/troubleshooting.md) — 13 类真实故障（04:00 跨日同步、EX 地图暗框、惯性滑偏、宿主重启恢复等）速查。
