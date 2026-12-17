#!/usr/bin/env python3
"""Generate, validate, and inspect maa-cli daily routine task configurations.

Pure Python standard library (zero third-party dependencies).
Subcommands:
  - generate: create a safe, portable maa-cli tasks/*.toml daily configuration
  - validate: dry-run validate a TOML task file or named task via `maa-cli run --dry-run`
  - activity: query today's open daily resource stages via `maa-cli activity`
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

CLIENT_CHOICES = ("Official", "Bilibili", "Txwy", "YoStarEN", "YoStarJP", "YoStarKR")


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


def _find_maa_cli() -> str:
    env_cli = os.environ.get("MAA_CLI")
    if env_cli and _safe_is_file(Path(env_cli)):
        return env_cli
    for name in ("maa-cli", "maa"):
        found = shutil.which(name)
        if found:
            return found
    if platform.system() == "Windows":
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            hits = glob.glob(str(Path(local_app) / "Microsoft/WinGet/Packages/*maa-cli*/maa-cli.exe"))
            if hits and _safe_is_file(Path(hits[0])):
                return hits[0]
    raise FileNotFoundError("Could not locate maa-cli binary; set MAA_CLI or add maa-cli to PATH.")


def _get_maa_config_dir(maa_cli: str) -> Path:
    proc = subprocess.run([maa_cli, "dir", "config"], capture_output=True, text=True, encoding="utf-8", timeout=8)
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError(f"Failed to resolve maa-cli config dir: {proc.stderr or proc.stdout}")
    return Path(proc.stdout.strip().splitlines()[-1].strip())


def _toml_value(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        return repr(val)
    if isinstance(val, str):
        escaped = val.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    if isinstance(val, list):
        return "[" + ", ".join(_toml_value(x) for x in val) + "]"
    raise TypeError(f"Unsupported TOML value type: {type(val).__name__}")


def _split_csv(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [x.strip() for x in raw.split(",") if x.strip()]


def _split_int_csv(raw: str | None) -> list[int]:
    if not raw:
        return []
    return [int(x.strip()) for x in raw.split(",") if x.strip()]


def build_daily_tasks(args: argparse.Namespace) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []

    if not args.no_startup:
        tasks.append(
            {
                "name": "启动游戏",
                "type": "StartUp",
                "params": {
                    "client_type": args.client,
                    "start_game_enabled": True,
                },
            }
        )

    if not args.no_recruit:
        recruit_params: dict[str, Any] = {
            "refresh": bool(args.recruit_refresh),
            "select": _split_int_csv(args.recruit_select),
            "confirm": _split_int_csv(args.recruit_confirm),
            "times": int(args.recruit_times),
            "expedite": bool(args.recruit_expedite),
        }
        tasks.append({"name": "公开招募", "type": "Recruit", "params": recruit_params})

    if not args.no_infrast:
        infrast_params: dict[str, Any] = {
            "mode": int(args.infrast_mode),
            "facility": _split_csv(args.infrast_facility),
            "drones": args.infrast_drones,
            "threshold": float(args.infrast_threshold),
            "dorm_trust_enabled": True,
        }
        if args.infrast_filename:
            infrast_params["filename"] = args.infrast_filename
        tasks.append({"name": "基建换班", "type": "Infrast", "params": infrast_params})

    if not args.no_mall:
        mall_params: dict[str, Any] = {
            "shopping": not args.no_shopping,
            "buy_first": _split_csv(args.mall_buy_first),
            "blacklist": _split_csv(args.mall_blacklist),
        }
        tasks.append({"name": "信用商店", "type": "Mall", "params": mall_params})

    if args.with_annihilation:
        tasks.append(
            {
                "name": "剿灭委托",
                "type": "Fight",
                "params": {
                    "stage": "Annihilation",
                    "medicine": 0,
                    "expiring_medicine": 0,
                    "stone": 0,
                    "series": 0,
                },
            }
        )

    if not args.no_fight:
        fight_params: dict[str, Any] = {
            "stage": args.stage,
            "medicine": int(args.medicine),
            "expiring_medicine": int(args.expiring_medicine),
            "stone": int(args.allow_stone),
            "series": int(args.series),
        }
        if args.times is not None:
            fight_params["times"] = int(args.times)
        tasks.append({"name": "理智作战", "type": "Fight", "params": fight_params})

    if not args.no_award:
        tasks.append(
            {
                "name": "领取奖励",
                "type": "Award",
                "params": {
                    "award": True,
                    "mail": True,
                    "recruit": True,
                    "orundum": True,
                    "mining": True,
                    "specialaccess": True,
                },
            }
        )

    if args.with_operbox:
        tasks.append({"name": "干员盒识别", "type": "OperBox", "params": {}})

    if args.with_depot:
        tasks.append({"name": "仓库识别", "type": "Depot", "params": {}})

    if args.with_closedown:
        tasks.append({"name": "关闭游戏", "type": "CloseDown", "params": {"client_type": args.client}})

    return tasks


def render_toml(client: str, tasks: list[dict[str, Any]]) -> str:
    lines = [
        "# Generated by arknights-auto/scripts/daily_task.py",
        f"client_type = {_toml_value(client)}",
        "",
    ]
    for task in tasks:
        lines.append("[[tasks]]")
        lines.append(f"name = {_toml_value(task['name'])}")
        lines.append(f"type = {_toml_value(task['type'])}")
        params = task.get("params") or {}
        if params:
            lines.append("[tasks.params]")
            for k, v in params.items():
                lines.append(f"{k} = {_toml_value(v)}")
        lines.append("")
    return "\n".join(lines)


def cmd_generate(args: argparse.Namespace) -> int:
    tasks = build_daily_tasks(args)
    if not tasks:
        raise ValueError("All task stages were disabled; nothing to generate.")

    toml_text = render_toml(args.client, tasks)

    if args.install:
        maa_cli = _find_maa_cli()
        cfg_dir = _get_maa_config_dir(maa_cli)
        out_path = cfg_dir / "tasks" / f"{args.name}.toml"
    elif args.output:
        out_path = Path(args.output)
    else:
        raise ValueError("Specify either --output <path> or --install.")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(toml_text, encoding="utf-8")

    summary = {
        "ok": True,
        "output": str(out_path),
        "client": args.client,
        "tasks": [t["type"] for t in tasks],
        "stone_budget": int(args.allow_stone),
        "medicine_budget": int(args.medicine),
        "expiring_medicine_hours": int(args.expiring_medicine),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    maa_cli = _find_maa_cli()

    if args.file:
        src = Path(args.file)
        if not _safe_is_file(src):
            raise FileNotFoundError(f"Task file not found: {src}")
        with tempfile.TemporaryDirectory(prefix="maa_validate_") as tmpdir:
            tmp_cfg = Path(tmpdir)
            (tmp_cfg / "tasks").mkdir(parents=True, exist_ok=True)
            (tmp_cfg / "profiles").mkdir(parents=True, exist_ok=True)
            (tmp_cfg / "cache").mkdir(parents=True, exist_ok=True)
            # Minimal valid profile so --dry-run runs cleanly in an isolated config dir
            (tmp_cfg / "profiles" / "default.toml").write_text(
                '[connection]\npreset = "ADB"\naddress = "127.0.0.1:5555"\n',
                encoding="utf-8",
            )
            dst = tmp_cfg / "tasks" / src.name
            shutil.copyfile(src, dst)
            env = os.environ.copy()
            env["MAA_CONFIG_DIR"] = str(tmp_cfg)
            env["MAA_CACHE_DIR"] = str(tmp_cfg / "cache")
            proc = subprocess.run(
                [maa_cli, "run", src.stem, "--dry-run", "--batch", "-vv"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                timeout=30,
            )
    elif args.task:
        proc = subprocess.run(
            [maa_cli, "run", args.task, "--dry-run", "--batch", "-vv"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
    else:
        raise ValueError("Specify either --file <path.toml> or --task <name>.")

    combined = "\n".join(x for x in (proc.stdout.strip(), proc.stderr.strip()) if x)
    print(
        json.dumps(
            {
                "ok": proc.returncode == 0,
                "returncode": proc.returncode,
                "output": combined,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if proc.returncode == 0 else 1


def cmd_activity(args: argparse.Namespace) -> int:
    maa_cli = _find_maa_cli()
    proc = subprocess.run(
        [maa_cli, "activity", args.client, "--batch"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20,
    )
    combined = "\n".join(x for x in (proc.stdout.strip(), proc.stderr.strip()) if x)
    print(
        json.dumps(
            {
                "ok": proc.returncode == 0,
                "client": args.client,
                "returncode": proc.returncode,
                "output": combined,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if proc.returncode == 0 else 1


def main() -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="Generate and validate maa-cli daily routine tasks.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_gen = sub.add_parser("generate", help="Generate a safe daily routine TOML task file.")
    p_gen.add_argument("--name", default="daily", help="Task name (without .toml when using --install).")
    p_gen.add_argument("--output", help="Explicit output .toml path.")
    p_gen.add_argument("--install", action="store_true", help="Write directly to $MAA_CONFIG_DIR/tasks/<name>.toml.")
    p_gen.add_argument("--client", choices=CLIENT_CHOICES, default="Official")
    p_gen.add_argument("--no-startup", action="store_true")
    p_gen.add_argument("--with-closedown", action="store_true")

    p_gen.add_argument("--no-recruit", action="store_true")
    p_gen.add_argument("--recruit-times", type=int, default=4)
    p_gen.add_argument("--recruit-refresh", action="store_true")
    p_gen.add_argument("--recruit-expedite", action="store_true")
    p_gen.add_argument("--recruit-select", default="4", help="Comma-separated star tiers to select (default: 4).")
    p_gen.add_argument("--recruit-confirm", default="3,4", help="Comma-separated star tiers to confirm (default: 3,4).")

    p_gen.add_argument("--no-infrast", action="store_true")
    p_gen.add_argument("--infrast-mode", type=int, default=0, help="0=default, 10000=custom shift JSON.")
    p_gen.add_argument("--infrast-facility", default="Mfg,Trade,Power,Control,Reception,Office,Dorm")
    p_gen.add_argument("--infrast-drones", default="Money")
    p_gen.add_argument("--infrast-threshold", type=float, default=0.3)
    p_gen.add_argument("--infrast-filename", help="Optional custom shift JSON filename under infrast/.")

    p_gen.add_argument("--no-mall", action="store_true")
    p_gen.add_argument("--no-shopping", action="store_true", help="Collect credits without purchasing.")
    p_gen.add_argument("--mall-buy-first", default="招聘许可,龙门币")
    p_gen.add_argument("--mall-blacklist", default="加急许可,家具零件,碳,碳素,碳素组")

    p_gen.add_argument("--with-annihilation", action="store_true", help="Include weekly Annihilation fight.")
    p_gen.add_argument("--no-fight", action="store_true")
    p_gen.add_argument("--stage", default="", help="Stage code (e.g. 1-7, CE-6, LS-6, Last, or empty for current).")
    p_gen.add_argument("--times", type=int, help="Max fight repetitions (omit for sanity limit).")
    p_gen.add_argument("--series", type=int, default=0, help="Proxy repeat (-1..10, 0=auto max).")
    p_gen.add_argument("--medicine", type=int, default=0, help="Regular sanity potions allowed (default 0).")
    p_gen.add_argument("--expiring-medicine", type=int, default=0, help="Use potions expiring within N hours (0=disabled).")
    p_gen.add_argument("--allow-stone", type=int, default=0, help="Originite Prime budget (default STRICT 0).")

    p_gen.add_argument("--no-award", action="store_true")
    p_gen.add_argument("--with-operbox", action="store_true", help="Include OperBox roster scan task.")
    p_gen.add_argument("--with-depot", action="store_true", help="Include Depot warehouse scan task.")

    p_val = sub.add_parser("validate", help="Dry-run validate a task file via maa-cli.")
    p_val.add_argument("--file", help="Path to a .toml task file.")
    p_val.add_argument("--task", help="Existing task name in $MAA_CONFIG_DIR/tasks/.")

    p_act = sub.add_parser("activity", help="Query open daily stages for a client.")
    p_act.add_argument("client", nargs="?", choices=CLIENT_CHOICES, default="Official")

    args = parser.parse_args()
    if args.cmd == "generate":
        return cmd_generate(args)
    if args.cmd == "validate":
        return cmd_validate(args)
    if args.cmd == "activity":
        return cmd_activity(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
