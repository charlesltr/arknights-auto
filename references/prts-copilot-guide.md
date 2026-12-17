# PRTS Plus 作业检索、干员盒匹配与安全适配指南

本文档说明如何精准解析《明日方舟》关卡代号、从 [PRTS Plus](https://prts.maa.plus/) 搜索适合用户干员盒的作业，并在本地安全适配后交给 `maa-cli` 执行。

---

## 1. 解析权威内部关卡 ID

`MaaResource/resource/stages.json` 经常缺少活动 S 关、EX 关或最新保全派驻分区。**请以 `Arknights-Tile-Pos/overview.json` 为权威来源**，或使用 [`../scripts/prts_copilot.py`](../scripts/prts_copilot.py)：

```bash
python scripts/prts_copilot.py stages "OS-S-"
python scripts/prts_copilot.py stages "act56side_ex"
python scripts/prts_copilot.py stages "日达诺夫" --remote
```

常见内部命名规律：
- **活动普通关**：`actXXside_01` ~ `actXXside_08`
- **活动 EX 关**：`actXXside_ex01` ~ `actXXside_ex08`
- **活动 S / MO 关**：`actXXside_s01` ~ `actXXside_s05`
- **突袭标记**：PRTS Plus 中突袭作业的 `stage_name` 有时带 `#f#` 后缀或设置 `difficulty: 2`（普通为 `1`，双难度通用为 `3`）
- **保全派驻 (SSS)**：`lt_01` ~ `lt_21` 等（在 `overview.json` 中映射为 `LT-1` ~ `LT-6` 具体地图）

---

## 2. PRTS Plus API 查询规范

`scripts/prts_copilot.py search` 已封装以下接口规则：

1. **常规关卡（主线 / 活动普通 / EX / S）**：
   - 接口：`GET https://prts.maa.plus/copilot/query?page=1&limit=15&order_by=views&desc=true&level_keyword=<stage_id>`
   - 命令：`python scripts/prts_copilot.py search act47side_ex08 --roster <box.xlsx> --only-owned`
2. **保全派驻（SSS）**：
   - ⚠️ **关键陷阱**：查询保全派驻时 `level_keyword` 参数会被服务端忽略，返回全站热门常规作业！**必须使用 `document=<园区中文名>`**（在脚本中加 `--sss`）：
   - 命令：`python scripts/prts_copilot.py search "日达诺夫园区" --sss --roster <box.xlsx> --only-owned`
3. **必读 `doc.details`（作者说明）**：
   - 作业作者常在 `doc.details` 中注明关键机制，例如：
     - 某干员**故意阵亡/被BOSS秒杀**属于正常轴（如“初雪死了不要重开，正常流程”），否则 Agent 在中途看图时可能误判失败并强行重开。
     - 必须携带的**活动装置**（如 `雪山降临1101` 的 `落雪防护装置`）或**特定潜能/模组要求**。
     - 建议使用的**导能元件**与**战术装备 A/B 方案**（保全派驻）。

---

## 3. 干员练度表（Box）匹配规则

`scripts/prts_copilot.py` 支持直接解析 `.xlsx`（纯标准库 `zipfile` + `xml.etree.ElementTree`，无需安装 `openpyxl`）、`.csv` 和 `.json`：

- **严格校验“是否已招募”**：不要把整张表中的所有干员名称都当作已拥有！表格常包含未招募干员（`是否已招募 == 否`）或 1 级未练干员。
- **精英化与技能判断**：
  - 核心输出/拐通常需要达到对应技能解锁等级（如 3 技能需 **精二 / E2**），若某高星核心仅 1 级未精二且用户未授权或无法借用助战，应优先挑选其他作业或启用助战（需用户同意）。
  - 若用户明确表示“练度不够没关系，有就行”，则按“是否已拥有”筛选，并在执行时移除 `requirements` 限制。
- **优先无助战**：默认优先选择全员自持的作业（配合 `--support-unit-usage 0`），因为突袭/借人往往会锁死后续的 `代理指挥` 解锁，且刷助战界面容易带来不稳定因素。

---

## 4. 作业安全适配清单（`adapt` 子命令）

在运行 `maa-cli copilot` 前，务必通过 `scripts/prts_copilot.py adapt` 对下载的原始作业进行规范化处理：

```bash
python scripts/prts_copilot.py adapt \
  --id 75445 \
  --stage-id act46side_s03 \
  --difficulty 1 \
  --protected "黍" \
  --fillers "黍,望,重岳,余" \
  --output copilots/s03_normal.json
```

脚本执行的核心安全规则：
1. **锁定关卡与难度**：显式写入 `stage_name` 与 `difficulty`（`1` 普通 / `2` 突袭），避免双用作业在错误模式下误判。
2. **清除练度限制（按用户意愿）**：默认剥离每位干员及分组候选中的 `"requirements"` 字段，并配合 CLI 参数 `--ignore-requirements`。
3. **保护指定干员（`--protected` / `--remove-from-group`）**：
   - 若用户要求某几位干员（例如信赖/填充位）**技能和模组都绝对不能改**，而作业的 `groups`（例如 `"奶盾"` 分组）里恰好包含了该干员（如 `"黍"`），MAA 选中它后就会按组设定切换其技能！
   - 使用 `--protected "黍"` 或 `--remove-from-group "奶盾:黍"`，只要组内还有其他可用干员（如 `"塞雷娅"`），脚本会自动将该受保护干员从组内剔除，从而既完成作业分组又保住原技能模组。
4. **安全填充编队（`--fillers`）**：
   - 当用户希望自动填满 12 人编队时，对未出现在原作业中的填充干员以 `{"name": "<op>", "skill": 0, "skill_usage": 0}` 格式追加，且**不带 `module` 和 `requirements` 字段**。
   - 经 `MAA` 运行日志实测确认：`skill: 0` 且不指定模组时，自动编队不会改动该干员当前装备的技能和模组。
5. **费用交换干员降级兜底（`--no-fill`）**：
   - 若作业核心包含会改变手牌最高/最低部署费用的干员（例如 `凛御银灰` 三技能交换费用），额外填充高费/低费干员可能打乱换费目标。遇到此类作业时，建议同时生成一份带 `--no-fill` 的备用 JSON，主版本翻车时无缝切换。
6. **危险动作白名单校验**：
   - 只允许 `Deploy`、`Retreat`、`Skill`、`SkillUsage`、`SpeedUp`、`SwitchSpeed`、`BulletTime`、`Output`、`SkillDaemon`、`Click`、`Swipe` 及其中文等价动作名；**严禁执行含 `Command` 等外部命令字段的公开作业**。
