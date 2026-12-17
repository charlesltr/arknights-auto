# 每日日常、一键长草与定时无人值守指南（Playbook D）

本文档整合了社区成熟日常方案（`MaaPilot`、`maa-dsh-skill`、`maa-arknights-ai-automation`、`maa-arknights-mcp`）与 `maa-cli` 任务编排规范，用于稳定执行每日长草、每周剿灭、定时无人值守及肉鸽/悖论模拟等衍生玩法。

---

## 1. `maa-cli` 日常任务机制说明

`maa-cli 0.7.x` **没有**独立的顶层 `infrast`、`recruit`、`mall` 或 `award` 子命令；所有日常模块必须通过 `$MAA_CONFIG_DIR/tasks/<task_name>.toml` 任务清单文件，配合 `maa-cli run <task_name>` 串联执行。

使用 [`../scripts/daily_task.py`](../scripts/daily_task.py) 可以一键生成并干跑校验标准任务文件：

```bash
# 1. 查询今日开放的活动关与资源关（避免刷错未开放关卡）
python scripts/daily_task.py activity Official

# 2. 生成并安装到 $MAA_CONFIG_DIR/tasks/daily.toml（默认 0 碎石、0 常驻药）
python scripts/daily_task.py generate --install --name daily --client Official --stage "1-7" --expiring-medicine 48

# 3. 不连接模拟器先干跑校验 TOML 语法与 MaaCore 参数
python scripts/daily_task.py validate --task daily

# 4. 正式执行日常
maa-cli run daily -a <serial> --batch -v --log-file="logs/daily.log"
```

> **Windows Subsystem for Android (WSA) 环境提醒**：若在 WSA 上运行，需在 `profiles/default.toml` 的 `[instance_options]` 中将 `touch_mode` 设为 `"adb"`（WSA 缺少原生 `/dev/input` 触控设备）。

---

## 2. Playbook D：标准日常执行流程 {#playbook-d}

### 2.1 推荐任务编排顺序
1. **`StartUp`**：启动游戏、处理每日登录/签到/公告弹窗、进入主界面。
2. **`Recruit`（公开招募）**：按预设星级识别词条并招募；默认关闭加急许可与刷新（除非用户授权）。
3. **`Infrast`（基建换班与收菜）**：按设施顺序换班并收取宿舍信赖；无人机默认加速贸易站（`Money`）。若有自定义排班 JSON，放到 `$MAA_CONFIG_DIR/infrast/` 并传入 `--infrast-mode 10000 --infrast-filename <file.json>`。
4. **`Mall`（信用商店）**：访问信用点商店收取每日信用；默认优先买 `招聘许可` / `龙门币`，屏蔽 `加急许可`、`家具零件`、`碳` 类浪费品（若只想收信用不购物可加 `--no-shopping`）。
5. **`Fight`（周常剿灭 + 刷理智）**：
   - 若本周剿灭未满且用户要求顺便清理，加 `--with-annihilation`（会在常规刷图前先打 `stage = "Annihilation"`）。
   - 常规刷图优先根据 `daily_task.py activity` 结果选择当前开放的活动代币关（如 `UR-8` / `UR-7`）或常规资源关（`1-7` / `CE-6` / `LS-6`），并设置 `series = 0` 自动开最大代理连战。
6. **`Award`（领取奖励 — 必须放在靠后位置！）**：在公招、基建、商店、作战全部完成后再执行，才能一次性领全当日活跃度、周常奖励、邮件与合成玉。
7. **`CloseDown`（可选）**：无人值守定时跑完后可加 `--with-closedown` 自动关游戏省资源。

### 2.2 三级理智资源控制策略
| 参数 | 含义 | 默认安全策略 |
| :--- | :--- | :--- |
| `--allow-stone` (`stone`) | 消耗至纯源石碎石次数 | **死守 `0`**，严禁在无人值守或未授权时 > 0 |
| `--medicine` (`medicine`) | 消耗常规不限时理智药数量 | 默认 `0`（仅用户明确允许吃药时开启） |
| `--expiring-medicine` (`expiring_medicine`) | 自动使用 `N` 小时内即将过期的临期药剂 | 推荐日常设为 `48` 或按用户偏好设为 `0` |

### 2.3 执行后双检
运行 [`../scripts/parse_maa_log.py`](../scripts/parse_maa_log.py) 解析多任务日志：
```bash
python scripts/parse_maa_log.py --log logs/daily.log --mode daily
```
核对 `tasks_summary` 中每个子任务状态均为 `Completed`，且 `sanity_refunded == false`；若出现异常，结合截图确认游戏内实际进度后再决定是否补跑单项任务。

---

## 3. 定时无人值守配置（Scheduled Cron Dailies）

### 3.1 在 Antigravity 中配置重复 Cron（推荐做法）
1. **查重防重复**：创建前和创建后均使用 `manage_task`（Action: `"list"`）核对当前已注册任务，绝不重复创建同类定时。
2. **使用重复 Cron 而非一次性计时器**：
   - `CronExpression`：建议避开 `04:00` 服务器跨日刷新峰值，例如 **`"40 4 * * *"`**（早班清体与换班）和 **`"40 16 * * *"`**（晚间防理智溢出 + 基建二次换班）。
   - `IsDaemon`：`true`（确保当前对话结束后定时仍在后台持久化存在）。
   - `ExactTiming`：`true`（按精确挂钟时间触发）。
   - `Prompt`（**自包含指令**，写明不要再次建定时）：
     > `定时日常（04:40）：按 skill arknights-auto 的 Playbook D 执行每日日常（0 碎石，仅用 48h 内临期理智药），完成后输出对账简报；这是每天重复的定时，不要新建定时任务。`
3. **运行环境准备**：无人值守运行需保持电脑不休眠、模拟器可用，且执行环境允许运行 `maa-cli` 与 `adb`。
4. **无人值守安全红线（Skip-and-Report）**：遇到未授权事项（源石消耗、限购礼包、卡池抽卡、未知强更弹窗、需要手动打的首通新图），**一律跳过并在日常简报中注明**，绝不擅自做主消耗核心资源。

### 3.2 跨平台操作系统级定时（无 Agent 也可运行）
如果目标电脑只需纯命令行定时跑完已生成的 `daily.toml`：
- **Windows 任务计划程序（PowerShell 创建每日 04:40 触发）**：
  ```powershell
  $action = New-ScheduledTaskAction -Execute "maa-cli.exe" -Argument "run daily --batch -a <serial>"
  $trigger = New-ScheduledTaskTrigger -Daily -At 04:40
  Register-ScheduledTask -TaskName "ArknightsDaily" -Action $action -Trigger $trigger
  ```
- **macOS / Linux `crontab`**：
  ```cron
  40 4 * * * maa-cli run daily --batch -a <serial> >> ~/arknights_daily.log 2>&1
  ```

---

## 4. 日常对账汇报模板

每次日常结束向用户输出简洁对账单：
- **基建资源状态**：理智 `起 -> 止`，**至纯源石 `前后一致（0 消耗）`**，临期/常规理智药消耗情况
- **各模块执行结果**：`StartUp` / `Recruit` / `Infrast` / `Mall` / `Annihilation` / `Fight`（所刷关卡与次数）/ `Award`
- **跳过与异常项**：是否有因权限或安全红线跳过的操作、是否出现代理翻车退还理智

---

## 5. 衍生长期玩法与干员盒联动

- **自动导出干员盒与仓库**：在 `daily_task.py generate` 中附加 `--with-operbox --with-depot`，可在日常结束时顺带运行 `OperBox` 与 `Depot` 识别任务。
- **集成战略（肉鸽）**：`maa-cli` 原生支持 `Phantom`、`Mizuki`、`Sami`、`Sarkaz`、`JieGarden` 五大主题：
  ```bash
  maa-cli roguelike Sarkaz --mode 0 --squad "指挥分队" --core-char "维什戴尔" -a <serial> --batch
  ```
  （`--mode 0` 刷分，`--mode 1` 刷源石锭投资；可用 `--starts-count N` 限制开局次数。）
- **悖论模拟抄作业**：
  ```bash
  maa-cli paradoxcopilot maa://<id> -a <serial> --batch -v
  ```

---

## 6. 参考开源设计来源

本日常模块借鉴并融合了以下社区开源项目的优秀实践（已全部去耦合为纯本地脚本与规范，无需安装额外依赖）：
- **`mansicer/MaaPilot`**：Antigravity 守护重复 Cron、自足提示词规范、源石红线与日常对账闭环。
- **`trueRISCOacnt/maa-dsh-skill`**：`maa-cli` 驱动 `StartUp` / `Recruit` / `Infrast` / `Mall` / `Award` / `Fight` / `OperBox` / `Depot` 全套日常编排。
- **`EagleRanger/maa-arknights-ai-automation`**：探测检查与分模块日常执行、模组/悖论模拟思路。
- **`Ichigo0820/maa-arknights-mcp`**：源石安全锁（强制 `stone=0`）、临期药剂与常驻药剂分离控制、WSA `touch_mode = "adb"` 适配。
