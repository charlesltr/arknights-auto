# 安全政策（Security Policy）

## 内置安全护栏

`arknights-auto` 在设计时包含以下防护机制，避免 AI Agent 在无人值守或读取外部作业时造成误操作或安全风险：

1. **公开作业动作白名单（`scripts/prts_copilot.py`）**：
   - 来自 PRTS Plus 或本地的作业 JSON 必须通过 `ALLOWED_ACTIONS` 校验，仅允许游戏内操作（`Deploy`、`Retreat`、`Skill`、`SkillUsage`、`SpeedUp`、`SwitchSpeed`、`BulletTime`、`Output`、`SkillDaemon`、`Click`、`Swipe` 及其等价中文动作），遇到 `Command` 等可执行外部系统命令的动作会立即报错中止。
2. **至纯源石与理智药隔离**：
   - `daily_task.py` 与工作流默认锁定 `stone = 0`、`medicine = 0`，将临期药（`expiring_medicine`）与常规药分开控制。
3. **只读自检与按需授权**：
   - `env_check.py` 仅做只读探测，不会自动修改系统配置、注册表或安装软件；所有安装与配置变更均要求先提示用户并获得确认。
4. **无凭证持久化**：
   - 本项目不收集、不存储账号密码、Cookie、Token 或用户练度文件。

## 报告安全问题

如果你发现任何安全隐患（如危险动作绕过、路径注入或配置越权修改），请勿直接在公开评论区贴出可利用细节，请通过 GitHub Security Advisories 或提交描述清晰的 Issue 联系维护者。
