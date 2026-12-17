# 参与贡献（Contributing Guide）

感谢关注 `arknights-auto`！欢迎提交 Issue、新模拟器适配、日常/活动剧本改进或脚本测试增强。

## 提交规范

1. **保持零硬编码与跨机可移植**：
   - 绝不在代码中硬编码本机路径（如个人家目录、盘符绝对路径）、个人设备序列号、代理地址或个人干员编队偏好。
   - 保持 `env_check.py`、`daily_task.py`、`prts_copilot.py`、`parse_maa_log.py` 纯 Python 3.9+ 标准库运行（OpenCV 仅作为 `adb_vision.py` 部分子命令的可选依赖）。
2. **切勿提交个人敏感数据**：
   - 不要将 `.xlsx`/`.csv` 干员练度表、游戏截图（`.png`）、运行日志（`.log`）或本地下载的作业 JSON 提交进仓库。
3. **遵循安全护栏**：
   - 不削弱 `stone = 0` 默认源石保护。
   - 不放宽 `prts_copilot.py` 的 `ALLOWED_ACTIONS` 白名单（禁止放行 `Command` 等外部命令动作）。

## 本地校验命令

提交 Pull Request 前请确保以下命令全部通过：

```bash
# 1. Python 语法检查（Linux/macOS 可直接 scripts/*.py；Windows PowerShell 逐个或用 python -c 编译）
python -c "import pathlib, py_compile; [py_compile.compile(str(p), doraise=True) for p in pathlib.Path('scripts').glob('*.py')]"

# 2. 运行基础帮助与逻辑自检
python scripts/env_check.py --help
python scripts/daily_task.py --help
python scripts/prts_copilot.py --help
python scripts/adb_vision.py --help
python scripts/parse_maa_log.py --help
```

同时确保所有新增或修改的 Markdown 相对链接均可解析到有效文件，并保持文档简洁清晰。
