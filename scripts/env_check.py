#!/usr/bin/env python3
"""Portable environment, multi-emulator & dependency readiness discovery.

Detects:
  - OS, Python, OpenCV/NumPy, and available package installers (winget/scoop/brew/cargo/uv/pip/git)
  - maa-cli binary, MaaCore library status, MaaResource overview.json, default.toml profile
  - Emulators on Windows/macOS/Linux: MuMu, LDPlayer, BlueStacks, Nox, MEmu, WSA, PlayCover
  - Emulator-bundled or system ADB & connected Android devices (with landscape wm size)
  - Optional MaaMCP server registration across Antigravity, Cursor, and Claude Code
  - Actionable `readiness` report (`missing_required` / `missing_optional`) + `--print-profile`
"""

from __future__ import annotations

import argparse
import glob
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


def _configure_utf8() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def _safe_is_file(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:
        return False


def _safe_exists(path: Path) -> bool:
    try:
        return path.exists()
    except OSError:
        return False


def _safe_stat_status(path: Path) -> str:
    try:
        return "present" if path.is_file() else "missing"
    except PermissionError:
        return "unknown_sandboxed"
    except OSError:
        return "missing"


def _safe_read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _run(cmd: list[str], timeout: int = 10) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except Exception as exc:
        return -1, "", str(exc)


def find_installers() -> dict[str, Any]:
    system = platform.system()
    tools: dict[str, Any] = {}
    for name in ("winget", "scoop", "brew", "cargo", "git", "uv", "uvx", "pip", "pip3"):
        tools[name] = shutil.which(name)
    if system == "Windows":
        tools["py"] = shutil.which("py")
    rc_pip, _, _ = _run([sys.executable, "-m", "pip", "--version"], timeout=5)
    tools["python_module_pip"] = rc_pip == 0
    return tools


def find_maa_cli() -> dict[str, Any]:
    candidates: list[Path] = []
    env_cli = os.environ.get("MAA_CLI")
    if env_cli:
        candidates.append(Path(env_cli))

    for name in ("maa-cli", "maa"):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))

    system = platform.system()
    if system == "Windows":
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            winget_glob = str(
                Path(local_app) / "Microsoft" / "WinGet" / "Packages" / "*maa-cli*" / "maa-cli.exe"
            )
            try:
                candidates.extend(Path(p) for p in glob.glob(winget_glob))
            except OSError:
                pass
        user_home = Path.home()
        candidates.extend(
            [
                user_home / "scoop" / "shims" / "maa-cli.exe",
                user_home / ".cargo" / "bin" / "maa-cli.exe",
            ]
        )
    else:
        user_home = Path.home()
        candidates.extend(
            [
                user_home / ".cargo" / "bin" / "maa-cli",
                user_home / ".local" / "bin" / "maa-cli",
                Path("/opt/homebrew/bin/maa-cli"),
                Path("/usr/local/bin/maa-cli"),
            ]
        )

    binary: Path | None = None
    for cand in candidates:
        if _safe_is_file(cand):
            binary = cand.resolve()
            break

    if not binary:
        return {"found": False, "path": None}

    info: dict[str, Any] = {"found": True, "path": str(binary)}
    rc, out, err = _run([str(binary), "version"])
    info["version_output"] = out or err

    for key in ("config", "data", "cache"):
        rc_d, out_d, _ = _run([str(binary), "dir", key])
        if rc_d == 0 and out_d:
            info[f"{key}_dir"] = out_d.splitlines()[-1].strip()

    data_dir = info.get("data_dir")
    if data_dir:
        lib_name = (
            "MaaCore.dll"
            if system == "Windows"
            else ("libMaaCore.dylib" if system == "Darwin" else "libMaaCore.so")
        )
        core_path = Path(data_dir) / "lib" / lib_name
        overview = Path(data_dir) / "MaaResource" / "resource" / "Arknights-Tile-Pos" / "overview.json"
        info["core_lib_path"] = str(core_path)
        info["core_installed"] = _safe_stat_status(core_path)
        info["tile_overview_path"] = str(overview)
        info["tile_overview_status"] = _safe_stat_status(overview)

    config_dir = info.get("config_dir")
    if config_dir:
        profile_toml = Path(config_dir) / "profiles" / "default.toml"
        info["default_profile_path"] = str(profile_toml)
        info["default_profile_status"] = _safe_stat_status(profile_toml)

    return info


def _get_running_processes_windows() -> list[dict[str, str]]:
    rc, out, _ = _run(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            (
                "Get-Process -ErrorAction SilentlyContinue | "
                "Where-Object { $_.ProcessName -match 'MuMu|Nemu|dnplayer|ldconsole|HD-Player|Nox|MEmu|WsaClient' } | "
                "ForEach-Object { '{0}|{1}' -f $_.ProcessName, ($_.Path -as [string]) }"
            ),
        ],
        timeout=8,
    )
    items: list[dict[str, str]] = []
    if rc == 0 and out:
        for line in out.splitlines():
            if "|" in line:
                name, path = line.split("|", 1)
                items.append({"name": name.strip(), "path": path.strip()})
    return items


def _reg_search_dirs(keyword: str) -> list[Path]:
    dirs: list[Path] = []
    for reg_root in (
        r"HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
        r"HKLM\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
        r"HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
    ):
        rc, out, _ = _run(["reg", "query", reg_root, "/s", "/f", keyword, "/d"], timeout=6)
        if rc == 0 and out:
            for m in re.finditer(r"([A-Za-z]:\\[^\r\n\"]+)", out):
                raw = Path(m.group(1).strip().rstrip("\\"))
                base = raw.parent if _safe_is_file(raw) else raw
                dirs.append(base)
    return dirs


def _pick_first_dir(candidates: list[Path], probe_files: tuple[str, ...]) -> Path | None:
    seen: set[str] = set()
    for cand in candidates:
        key = str(cand).lower()
        if key in seen or not _safe_exists(cand):
            continue
        seen.add(key)
        if any(_safe_is_file(cand / f) for f in probe_files):
            return cand
    return None


def _detect_mumu_win(procs: list[dict[str, str]]) -> dict[str, Any]:
    cands: list[Path] = []
    if os.environ.get("MUMU_DIR"):
        cands.append(Path(os.environ["MUMU_DIR"]))
    for p in procs:
        if re.search(r"mumu|nemu", p["name"], re.I) and p["path"]:
            cands.append(Path(p["path"]).parent)
    for d in _reg_search_dirs("MuMu"):
        cands.extend([d, d / "nx_main", d / "shell"])
    for drive in ("C:", "D:", "E:", "F:"):
        for sub in (
            "Program Files/Netease/MuMu/nx_main",
            "Program Files/Netease/MuMuPlayer-12.0/shell",
            "Program Files/Netease/MuMuPlayerGlobal-12.0/shell",
            "Netease/MuMu/nx_main",
            "MuMu/nx_main",
        ):
            cands.append(Path(f"{drive}/{sub}"))

    found = _pick_first_dir(cands, ("MuMuManager.exe", "MuMuNxMain.exe", "MuMuPlayer.exe", "adb.exe"))
    if not found:
        return {"found": False}
    mgr = found / "MuMuManager.exe"
    main = found / "MuMuNxMain.exe"
    if not _safe_is_file(main):
        main = found / "MuMuPlayer.exe"
    adb = found / "adb.exe"
    running = any(re.search(r"mumu|nemu", p["name"], re.I) for p in procs)
    res: dict[str, Any] = {
        "found": True,
        "running": running,
        "dir": str(found),
        "manager_exe": str(mgr) if _safe_is_file(mgr) else None,
        "main_exe": str(main) if _safe_is_file(main) else None,
        "adb_exe": str(adb) if _safe_is_file(adb) else None,
        "default_addresses": ["127.0.0.1:16384", "127.0.0.1:7555"],
        "recommended_touch_mode": "MaaTouch",
    }
    if _safe_is_file(mgr):
        rc_m, m_out, _ = _run([str(mgr), "info", "-v", "0"], timeout=5)
        if rc_m == 0 and m_out:
            try:
                res["instance_0"] = json.loads(m_out)
            except json.JSONDecodeError:
                pass
    return res


def _detect_ldplayer_win(procs: list[dict[str, str]]) -> dict[str, Any]:
    cands: list[Path] = []
    if os.environ.get("LDPLAYER_DIR"):
        cands.append(Path(os.environ["LDPLAYER_DIR"]))
    for p in procs:
        if re.search(r"dnplayer|ldconsole", p["name"], re.I) and p["path"]:
            cands.append(Path(p["path"]).parent)
    for d in _reg_search_dirs("LDPlayer"):
        cands.append(d)
    for drive in ("C:", "D:", "E:", "F:"):
        for sub in (
            "LDPlayer/LDPlayer9",
            "leidian/LDPlayer9",
            "LDPlayer/LDPlayer5",
            "LDPlayer/LDPlayer4.0",
            "ChangZhi/dnplayer2",
            "Program Files/LDPlayer/LDPlayer9",
        ):
            cands.append(Path(f"{drive}/{sub}"))

    found = _pick_first_dir(cands, ("ldconsole.exe", "dnplayer.exe", "adb.exe"))
    if not found:
        return {"found": False}
    console = found / "ldconsole.exe"
    main = found / "dnplayer.exe"
    adb = found / "adb.exe"
    return {
        "found": True,
        "running": any(re.search(r"dnplayer|ldconsole", p["name"], re.I) for p in procs),
        "dir": str(found),
        "console_exe": str(console) if _safe_is_file(console) else None,
        "main_exe": str(main) if _safe_is_file(main) else None,
        "adb_exe": str(adb) if _safe_is_file(adb) else None,
        "default_addresses": ["emulator-5554", "127.0.0.1:5555"],
        "recommended_touch_mode": "MaaTouch",
    }


def _detect_bluestacks_win(procs: list[dict[str, str]]) -> dict[str, Any]:
    cands: list[Path] = []
    if os.environ.get("BLUESTACKS_DIR"):
        cands.append(Path(os.environ["BLUESTACKS_DIR"]))
    for p in procs:
        if re.search(r"HD-Player", p["name"], re.I) and p["path"]:
            cands.append(Path(p["path"]).parent)
    for drive in ("C:", "D:", "E:", "F:"):
        for sub in ("Program Files/BlueStacks_nxt", "Program Files/BlueStacks_nxt_cn"):
            cands.append(Path(f"{drive}/{sub}"))

    found = _pick_first_dir(cands, ("HD-Player.exe", "HD-Adb.exe"))
    ports: list[str] = []
    prog_data = os.environ.get("ProgramData")
    if prog_data:
        for sub in ("BlueStacks_nxt/bluestacks.conf", "BlueStacks_nxt_cn/bluestacks.conf"):
            text = _safe_read_text(Path(prog_data) / sub)
            if text:
                for m in re.finditer(r'bst\.instance\.[^.]+\.status\.adb_port\s*=\s*"?(\d+)"?', text):
                    addr = f"127.0.0.1:{m.group(1)}"
                    if addr not in ports:
                        ports.append(addr)

    if not found and not ports:
        return {"found": False}
    main = (found / "HD-Player.exe") if found else None
    adb = (found / "HD-Adb.exe") if found else None
    return {
        "found": True,
        "running": any(re.search(r"HD-Player", p["name"], re.I) for p in procs),
        "dir": str(found) if found else None,
        "main_exe": str(main) if main and _safe_is_file(main) else None,
        "adb_exe": str(adb) if adb and _safe_is_file(adb) else None,
        "default_addresses": ports or ["127.0.0.1:5555"],
        "recommended_touch_mode": "MaaTouch",
    }


def _detect_nox_win(procs: list[dict[str, str]]) -> dict[str, Any]:
    cands: list[Path] = []
    if os.environ.get("NOX_DIR"):
        cands.append(Path(os.environ["NOX_DIR"]))
    for p in procs:
        if re.search(r"^Nox", p["name"], re.I) and p["path"]:
            cands.append(Path(p["path"]).parent)
    for drive in ("C:", "D:", "E:", "F:"):
        for sub in ("Program Files/Nox/bin", "Program Files (x86)/Nox/bin", "Nox/bin"):
            cands.append(Path(f"{drive}/{sub}"))
    found = _pick_first_dir(cands, ("Nox.exe", "NoxConsole.exe", "nox_adb.exe"))
    if not found:
        return {"found": False}
    adb = found / "nox_adb.exe"
    if not _safe_is_file(adb):
        adb = found / "adb.exe"
    console = found / "NoxConsole.exe"
    main = found / "Nox.exe"
    return {
        "found": True,
        "running": any(re.search(r"^Nox", p["name"], re.I) for p in procs),
        "dir": str(found),
        "console_exe": str(console) if _safe_is_file(console) else None,
        "main_exe": str(main) if _safe_is_file(main) else None,
        "adb_exe": str(adb) if _safe_is_file(adb) else None,
        "default_addresses": ["127.0.0.1:62001"],
        "recommended_touch_mode": "MaaTouch",
    }


def _detect_memu_win(procs: list[dict[str, str]]) -> dict[str, Any]:
    cands: list[Path] = []
    if os.environ.get("MEMU_DIR"):
        cands.append(Path(os.environ["MEMU_DIR"]))
    for p in procs:
        if re.search(r"MEmu", p["name"], re.I) and p["path"]:
            cands.append(Path(p["path"]).parent)
    for drive in ("C:", "D:", "E:", "F:"):
        for sub in ("Program Files/Microvirt/MEmu", "Microvirt/MEmu"):
            cands.append(Path(f"{drive}/{sub}"))
    found = _pick_first_dir(cands, ("MEmu.exe", "MEmuConsole.exe", "adb.exe"))
    if not found:
        return {"found": False}
    adb = found / "adb.exe"
    console = found / "MEmuConsole.exe"
    main = found / "MEmu.exe"
    return {
        "found": True,
        "running": any(re.search(r"MEmu", p["name"], re.I) for p in procs),
        "dir": str(found),
        "console_exe": str(console) if _safe_is_file(console) else None,
        "main_exe": str(main) if _safe_is_file(main) else None,
        "adb_exe": str(adb) if _safe_is_file(adb) else None,
        "default_addresses": ["127.0.0.1:21503"],
        "recommended_touch_mode": "MaaTouch",
    }


def _detect_wsa_win(procs: list[dict[str, str]]) -> dict[str, Any]:
    running = any(re.search(r"WsaClient", p["name"], re.I) for p in procs)
    pkg_exists = False
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        try:
            pkg_exists = bool(
                glob.glob(str(Path(local_app) / "Packages" / "MicrosoftCorporationII.WindowsSubsystemForAndroid*"))
            )
        except OSError:
            pass
    if not running and not pkg_exists:
        return {"found": False}
    return {
        "found": True,
        "running": running,
        "default_addresses": ["127.0.0.1:58526"],
        "recommended_touch_mode": "adb",
    }


def find_emulators() -> dict[str, Any]:
    system = platform.system()
    info: dict[str, Any] = {}
    if system == "Windows":
        procs = _get_running_processes_windows()
        info["running_emulator_processes"] = sorted({p["name"] for p in procs})
        info["mumu"] = _detect_mumu_win(procs)
        info["ldplayer"] = _detect_ldplayer_win(procs)
        info["bluestacks"] = _detect_bluestacks_win(procs)
        info["nox"] = _detect_nox_win(procs)
        info["memu"] = _detect_memu_win(procs)
        info["wsa"] = _detect_wsa_win(procs)
    elif system == "Darwin":
        mumu_app = Path("/Applications/MuMuPlayer.app")
        playcover_app = Path("/Applications/PlayCover.app")
        info["mumu"] = {
            "found": _safe_exists(mumu_app),
            "dir": str(mumu_app) if _safe_exists(mumu_app) else None,
            "default_addresses": ["127.0.0.1:16384", "127.0.0.1:7555"],
            "recommended_touch_mode": "MaaTouch",
        }
        info["playcover"] = {
            "found": _safe_exists(playcover_app),
            "dir": str(playcover_app) if _safe_exists(playcover_app) else None,
            "preset": "PlayCover",
        }
    else:
        for tool_name in ("waydroid", "genymotion"):
            p = shutil.which(tool_name)
            info[tool_name] = {"found": bool(p), "path": p}
    return info


def find_adb(emulator_info: dict[str, Any]) -> str | None:
    env_adb = os.environ.get("ADB_PATH")
    if env_adb and _safe_is_file(Path(env_adb)):
        return env_adb

    emu_keys = ("mumu", "ldplayer", "bluestacks", "nox", "memu")
    # Prefer bundled ADB from an actively running emulator first
    for running_first in (True, False):
        for key in emu_keys:
            emu = emulator_info.get(key)
            if not isinstance(emu, dict) or not emu.get("found"):
                continue
            if running_first and not emu.get("running"):
                continue
            adb_exe = emu.get("adb_exe")
            if adb_exe and _safe_is_file(Path(adb_exe)):
                return adb_exe

    return shutil.which("adb")


def inspect_adb(adb_path: str | None, connect_addr: str | None, serial: str | None) -> dict[str, Any]:
    if not adb_path:
        return {"found": False, "path": None, "devices": []}

    result: dict[str, Any] = {"found": True, "path": adb_path, "devices": []}
    if connect_addr:
        rc_c, out_c, err_c = _run([adb_path, "connect", connect_addr], timeout=10)
        result["connect_result"] = {"address": connect_addr, "rc": rc_c, "output": out_c or err_c}

    rc, out, err = _run([adb_path, "devices", "-l"], timeout=10)
    if rc != 0:
        result["error"] = err or out
        return result

    devices: list[dict[str, Any]] = []
    for line in out.splitlines()[1:]:
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        dev_serial = parts[0]
        state = parts[1] if len(parts) > 1 else "unknown"
        dev_entry: dict[str, Any] = {"serial": dev_serial, "state": state, "detail": " ".join(parts[2:])}
        if state == "device" and (serial is None or dev_serial == serial):
            rc_sz, out_sz, _ = _run([adb_path, "-s", dev_serial, "shell", "wm", "size"], timeout=8)
            m = re.search(r"(\d+)x(\d+)", out_sz)
            if m:
                w, h = int(m.group(1)), int(m.group(2))
                dev_entry["wm_size"] = f"{w}x{h}"
                dev_entry["landscape_size"] = f"{max(w, h)}x{min(w, h)}"
        devices.append(dev_entry)
    result["devices"] = devices
    return result


def find_maa_mcp() -> dict[str, Any]:
    mcp_bin = shutil.which("maa-mcp")
    mcp_server_bin = shutil.which("maa-mcp-server")
    cfg_candidates = [
        ("antigravity", Path.home() / ".gemini" / "config" / "mcp_config.json"),
        ("cursor", Path.home() / ".cursor" / "mcp.json"),
        ("claude", Path.home() / ".claude.json"),
    ]
    registered_clients: list[dict[str, Any]] = []
    for client_name, cfg_path in cfg_candidates:
        if not _safe_is_file(cfg_path):
            continue
        raw = _safe_read_text(cfg_path)
        if not raw:
            continue
        try:
            cfg = json.loads(raw)
        except Exception:
            continue
        servers = cfg.get("mcpServers", {})
        if isinstance(servers, dict):
            for k, v in servers.items():
                if "maa" in k.lower() and isinstance(v, dict):
                    registered_clients.append(
                        {"client": client_name, "config_path": str(cfg_path), "server_name": k, "command": v.get("command")}
                    )

    return {
        "maa_mcp_in_path": mcp_bin,
        "maa_mcp_server_in_path": mcp_server_bin,
        "registered": bool(registered_clients),
        "registrations": registered_clients,
    }


def build_readiness(
    os_info: dict[str, Any],
    maa_cli: dict[str, Any],
    emulators: dict[str, Any],
    adb_info: dict[str, Any],
    maa_mcp: dict[str, Any],
) -> dict[str, Any]:
    detected_emus = [
        k for k, v in emulators.items() if isinstance(v, dict) and v.get("found")
    ]
    candidate_addrs: list[str] = []
    for k in detected_emus:
        for addr in emulators[k].get("default_addresses", []):
            if addr not in candidate_addrs:
                candidate_addrs.append(addr)

    online_devices = [d for d in adb_info.get("devices", []) if d.get("state") == "device"]
    has_playcover = bool(emulators.get("playcover", {}).get("found"))

    missing_required: list[dict[str, str]] = []
    missing_optional: list[dict[str, str]] = []

    if not maa_cli.get("found"):
        missing_required.append(
            {
                "id": "maa_cli",
                "reason": "未检测到 maa-cli 可执行文件。",
                "suggested_action": "Windows 运行 winget install MaaAssistantArknights.maa-cli；macOS/Linux 从 GitHub Releases 或 cargo/brew 安装后执行 maa-cli install -v。",
            }
        )
    else:
        if maa_cli.get("core_installed") == "missing":
            missing_required.append(
                {
                    "id": "maa_core_resources",
                    "reason": "已安装 maa-cli，但未检测到 MaaCore 核心库或资源文件。",
                    "suggested_action": "执行 maa-cli install -v 下载 MaaCore 与 MaaResource。",
                }
            )
        if maa_cli.get("default_profile_status") == "missing":
            missing_required.append(
                {
                    "id": "maa_profile",
                    "reason": "未检测到 default.toml 连接配置。",
                    "suggested_action": "运行 env_check.py --print-profile 生成模板并写入 <config_dir>/profiles/default.toml。",
                }
            )

    if not adb_info.get("found") and not has_playcover:
        missing_required.append(
            {
                "id": "adb",
                "reason": "未找到模拟器自带 adb 或系统 PATH 中的 adb。",
                "suggested_action": "安装并启动安卓模拟器（或安装 Android Platform-Tools 并确保 adb 在 PATH 中）。",
            }
        )
    elif not online_devices and not has_playcover:
        if detected_emus:
            missing_required.append(
                {
                    "id": "emulator_not_connected",
                    "reason": f"检测到模拟器 {detected_emus}，但当前无在线 ADB 设备。",
                    "suggested_action": f"启动模拟器并开启 ADB 调试，随后尝试 adb connect {candidate_addrs[0] if candidate_addrs else '<host:port>'}。",
                }
            )
        else:
            missing_required.append(
                {
                    "id": "emulator_or_device",
                    "reason": "未检测到任何已安装的安卓模拟器，且无在线 ADB 真机。",
                    "suggested_action": "请用户安装支持的模拟器（MuMu / 雷电 / 蓝叠 / 夜神 / 逍遥 / WSA）或开启真机 USB/无线调试。",
                }
            )

    if not (os_info.get("has_cv2") and os_info.get("has_numpy")):
        missing_optional.append(
            {
                "id": "opencv_numpy",
                "reason": "当前 Python 环境缺少 opencv-python 或 numpy。",
                "suggested_action": "可选安装 pip install opencv-python numpy（用于 adb_vision.py 自动检测地图关卡框；不装也可仅靠截图+OCR使用）。",
            }
        )

    if not maa_mcp.get("registered") and not maa_mcp.get("maa_mcp_in_path"):
        missing_optional.append(
            {
                "id": "maa_mcp",
                "reason": "未检测到 MaaMCP 服务（仅可选 Stack B 需要）。",
                "suggested_action": "默认轻量栈无需安装；若用户明确需要 MCP OCR/流水线，按 references/setup-and-connection.md 安装并注册 MaaMCP。",
            }
        )

    ready = not missing_required
    return {
        "status": "ready" if ready else "needs_setup",
        "detected_emulators": detected_emus,
        "candidate_adb_addresses": candidate_addrs,
        "online_device_count": len(online_devices),
        "missing_required": missing_required,
        "missing_optional": missing_optional,
    }


def render_profile_toml(
    emulators: dict[str, Any],
    adb_info: dict[str, Any],
) -> str:
    if platform.system() == "Darwin" and emulators.get("playcover", {}).get("found"):
        return '[connection]\npreset = "PlayCover"\naddress = "127.0.0.1:1717"\n'

    online = [d for d in adb_info.get("devices", []) if d.get("state") == "device"]
    adb_path = adb_info.get("path") or "<PATH_TO_ADB>"

    chosen_emu: dict[str, Any] | None = None
    chosen_name: str | None = None
    for running_first in (True, False):
        for key in ("mumu", "ldplayer", "bluestacks", "nox", "memu", "wsa"):
            emu = emulators.get(key)
            if isinstance(emu, dict) and emu.get("found"):
                if running_first and not emu.get("running"):
                    continue
                chosen_emu = emu
                chosen_name = key
                break
        if chosen_emu:
            break

    address = (
        online[0]["serial"]
        if online
        else (
            chosen_emu["default_addresses"][0]
            if chosen_emu and chosen_emu.get("default_addresses")
            else "127.0.0.1:16384"
        )
    )
    touch_mode = chosen_emu.get("recommended_touch_mode", "MaaTouch") if chosen_emu else "MaaTouch"
    adb_escaped = str(adb_path).replace("\\", "\\\\")
    header = f"# Auto-suggested profile for {chosen_name or 'generic ADB device'}"
    return (
        f"{header}\n"
        f"[connection]\n"
        f'preset = "ADB"\n'
        f'adb_path = "{adb_escaped}"\n'
        f'address = "{address}"\n'
        f'config = "General"\n\n'
        f"[instance_options]\n"
        f'touch_mode = "{touch_mode}"\n'
    )


def main() -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="Inspect Arknights automation environment and readiness.")
    parser.add_argument("--connect", help="Optional ADB address to connect first (e.g. 127.0.0.1:16384).")
    parser.add_argument("--serial", help="Optional specific ADB serial to query resolution for.")
    parser.add_argument(
        "--print-profile",
        action="store_true",
        help="Print a tailored maa-cli default.toml profile template instead of JSON.",
    )
    args = parser.parse_args()

    os_info = {
        "system": platform.system(),
        "release": platform.release(),
        "python_version": platform.python_version(),
        "python_executable": sys.executable,
        "has_cv2": importlib.util.find_spec("cv2") is not None,
        "has_numpy": importlib.util.find_spec("numpy") is not None,
    }
    emulators = find_emulators()
    adb_path = find_adb(emulators)
    adb_info = inspect_adb(adb_path, args.connect, args.serial)

    if args.print_profile:
        print(render_profile_toml(emulators, adb_info))
        return 0

    maa_cli = find_maa_cli()
    maa_mcp = find_maa_mcp()
    installers = find_installers()
    readiness = build_readiness(os_info, maa_cli, emulators, adb_info, maa_mcp)

    payload = {
        "readiness": readiness,
        "os": os_info,
        "available_installers": installers,
        "maa_cli": maa_cli,
        "emulators": emulators,
        "adb": adb_info,
        "maa_mcp": maa_mcp,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
