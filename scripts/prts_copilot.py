#!/usr/bin/env python3
"""Portable PRTS Plus API client, operator box matcher, and safe copilot adapter.

Pure Python standard library (zero third-party dependencies).
Supports:
  - stages: resolve authoritative stage IDs from local MaaResource overview.json or prts.maa.plus
  - search: query PRTS Plus copilots (supports --sss using document= for SSS zones) & filter by roster
  - adapt: download/read copilot JSON, strip requirements, protect specified operators,
           optionally auto-fill <12 squads with skill:0/skill_usage:0, and enforce ALLOWED_ACTIONS.
"""

from __future__ import annotations

import argparse
import csv
import glob
import json
import os
import platform
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

PRTS_BASE = "https://prts.maa.plus"
USER_AGENT = "Mozilla/5.0 (compatible; arknights-auto-skill/1.0)"

ALLOWED_ACTIONS = {
    "Deploy",
    "Retreat",
    "Skill",
    "SkillUsage",
    "SpeedUp",
    "SwitchSpeed",
    "BulletTime",
    "Output",
    "SkillDaemon",
    "Click",
    "Swipe",
    "部署",
    "撤退",
    "技能",
    "技能用法",
    "二倍速",
    "子弹时间",
    "打印",
    "摆完挂机",
}


def _configure_utf8() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def _http_get_json(url: str, timeout: int = 20) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _safe_is_file(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:
        return False


def _find_maa_cli_binary() -> str | None:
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
            if hits:
                return hits[0]
    return None


def _find_local_overview() -> Path | None:
    cli = _find_maa_cli_binary()
    if cli:
        try:
            proc = subprocess.run(
                [cli, "dir", "data"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=8,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                data_dir = Path(proc.stdout.strip().splitlines()[-1].strip())
                ov = data_dir / "MaaResource" / "resource" / "Arknights-Tile-Pos" / "overview.json"
                if _safe_is_file(ov):
                    return ov
        except Exception:
            pass
    # Common defaults
    if platform.system() == "Windows":
        appdata = os.environ.get("APPDATA")
        if appdata:
            ov = Path(appdata) / "loong/maa/data/MaaResource/resource/Arknights-Tile-Pos/overview.json"
            if _safe_is_file(ov):
                return ov
    else:
        for base in (
            Path.home() / ".local/share/maa/data",
            Path.home() / "Library/Application Support/maa/data",
        ):
            ov = base / "MaaResource/resource/Arknights-Tile-Pos/overview.json"
            if _safe_is_file(ov):
                return ov
    return None


def _col_index(cell_ref: str) -> int:
    col = 0
    for ch in cell_ref:
        if ch.isalpha():
            col = col * 26 + (ord(ch.upper()) - ord("A") + 1)
        else:
            break
    return col - 1


def _read_xlsx_rows(path: Path) -> list[list[str]]:
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(path) as zf:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", ns):
                texts = [t.text or "" for t in si.iter(f"{{{ns['m']}}}t")]
                shared.append("".join(texts))

        sheet_name = "xl/worksheets/sheet1.xml"
        if sheet_name not in zf.namelist():
            sheets = sorted(n for n in zf.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
            if not sheets:
                raise ValueError(f"No worksheet found in {path}")
            sheet_name = sheets[0]

        sroot = ET.fromstring(zf.read(sheet_name))
        rows: list[list[str]] = []
        for row_el in sroot.findall(".//m:sheetData/m:row", ns):
            row_map: dict[int, str] = {}
            max_idx = -1
            for c in row_el.findall("m:c", ns):
                ref = c.attrib.get("r", "")
                idx = _col_index(ref) if ref else (max_idx + 1)
                max_idx = max(max_idx, idx)
                ctype = c.attrib.get("t", "")
                val = ""
                if ctype == "inlineStr":
                    val = "".join(t.text or "" for t in c.iter(f"{{{ns['m']}}}t"))
                else:
                    v_el = c.find("m:v", ns)
                    if v_el is not None and v_el.text is not None:
                        if ctype == "s":
                            s_idx = int(v_el.text)
                            val = shared[s_idx] if 0 <= s_idx < len(shared) else v_el.text
                        else:
                            val = v_el.text
                row_map[idx] = val.strip()
            if max_idx >= 0:
                rows.append([row_map.get(i, "") for i in range(max_idx + 1)])
        return rows


def load_roster(roster_path: Path | None, unowned_csv: str | None) -> tuple[set[str] | None, set[str], dict[str, dict[str, str]]]:
    """Return (owned_names_or_None, explicit_unowned_names, operator_meta)."""
    owned: set[str] | None = None
    unowned: set[str] = set()
    meta: dict[str, dict[str, str]] = {}

    if unowned_csv:
        unowned.update(x.strip() for x in unowned_csv.split(",") if x.strip())

    if roster_path:
        suffix = roster_path.suffix.lower()
        rows: list[list[str]] = []
        if suffix == ".xlsx":
            rows = _read_xlsx_rows(roster_path)
        elif suffix == ".csv":
            with roster_path.open("r", encoding="utf-8-sig", newline="") as f:
                rows = [r for r in csv.reader(f)]
        elif suffix == ".json":
            raw = json.loads(roster_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                owned = set()
                for item in raw:
                    if isinstance(item, str):
                        owned.add(item.strip())
                    elif isinstance(item, dict):
                        name = str(item.get("name") or item.get("干员") or "").strip()
                        if not name:
                            continue
                        own_flag = item.get("own", item.get("owned", True))
                        if str(own_flag).lower() in ("true", "1", "yes", "是"):
                            owned.add(name)
                            meta[name] = {k: str(v) for k, v in item.items()}
                        else:
                            unowned.add(name)
                return owned, unowned, meta
        else:
            raise ValueError(f"Unsupported roster format: {suffix} (use .xlsx, .csv, or .json)")

        if rows:
            headers = [h.strip() for h in rows[0]]
            name_col = next((i for i, h in enumerate(headers) if any(k in h.lower() for k in ("干员", "名称", "姓名", "name"))), 0)
            own_col = next((i for i, h in enumerate(headers) if any(k in h.lower() for k in ("招募", "拥有", "持有", "own"))), None)
            elite_col = next((i for i, h in enumerate(headers) if any(k in h.lower() for k in ("精英", "elite"))), None)
            level_col = next((i for i, h in enumerate(headers) if any(k in h.lower() for k in ("等级", "level", "lv"))), None)

            owned = set()
            for r in rows[1:]:
                if name_col >= len(r):
                    continue
                name = r[name_col].strip()
                if not name:
                    continue
                is_owned = True
                if own_col is not None and own_col < len(r):
                    flag = r[own_col].strip().lower()
                    if flag in ("否", "false", "0", "no", "n", "未招募", ""):
                        is_owned = False
                if is_owned:
                    owned.add(name)
                    info: dict[str, str] = {}
                    if elite_col is not None and elite_col < len(r):
                        info["elite"] = r[elite_col].strip()
                    if level_col is not None and level_col < len(r):
                        info["level"] = r[level_col].strip()
                    if info:
                        meta[name] = info
                else:
                    unowned.add(name)

    return owned, unowned, meta


def _is_owned(name: str, owned: set[str] | None, unowned: set[str]) -> bool:
    if name in unowned:
        return False
    if owned is not None:
        return name in owned
    return True


def cmd_stages(args: argparse.Namespace) -> int:
    kw = args.keyword.lower()
    results: list[dict[str, Any]] = []

    ov_path = Path(args.overview) if args.overview else _find_local_overview()
    if ov_path and _safe_is_file(ov_path) and not args.remote:
        data = json.loads(ov_path.read_text(encoding="utf-8"))
        entries = data.values() if isinstance(data, dict) else data
        for item in entries:
            if not isinstance(item, dict):
                continue
            blob = json.dumps(item, ensure_ascii=False).lower()
            if kw in blob:
                results.append(item)
        print(json.dumps({"source": str(ov_path), "count": len(results), "matches": results[: args.limit]}, ensure_ascii=False, indent=2))
        return 0

    resp = _http_get_json(f"{PRTS_BASE}/arknights/level")
    for item in resp.get("data", []):
        blob = " ".join(str(item.get(k, "")) for k in ("level_id", "stage_id", "cat_one", "cat_two", "cat_three", "name")).lower()
        if kw in blob:
            results.append(item)
    print(json.dumps({"source": f"{PRTS_BASE}/arknights/level", "count": len(results), "matches": results[: args.limit]}, ensure_ascii=False, indent=2))
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    owned, unowned, meta = load_roster(Path(args.roster) if args.roster else None, args.unowned)
    params: dict[str, Any] = {
        "page": args.page,
        "limit": args.limit,
        "order_by": args.order_by,
        "desc": "true",
    }
    if args.sss:
        params["document"] = args.query
    else:
        params["level_keyword"] = args.query

    url = f"{PRTS_BASE}/copilot/query?{urllib.parse.urlencode(params)}"
    resp = _http_get_json(url)
    raw_items = resp.get("data", {}).get("data", [])

    candidates: list[dict[str, Any]] = []
    for item in raw_items:
        cid = item.get("id")
        views = item.get("views", 0)
        try:
            content = json.loads(item["content"])
        except Exception:
            continue

        opers = content.get("opers", [])
        groups = content.get("groups", [])
        missing_ops: list[str] = []
        missing_groups: list[str] = []

        for op in opers:
            name = op.get("name", "")
            if name and not _is_owned(name, owned, unowned):
                missing_ops.append(name)

        for grp in groups:
            gname = grp.get("name", "")
            g_ops = [o.get("name", "") for o in grp.get("opers", []) if o.get("name")]
            if g_ops and not any(_is_owned(n, owned, unowned) for n in g_ops):
                missing_groups.append(f"{gname}({','.join(g_ops)})")

        if args.only_owned and (missing_ops or missing_groups):
            continue

        doc = content.get("doc", {})
        details = doc.get("details", "")
        if not args.show_details and len(details) > 220:
            details = details[:220] + "..."

        op_summaries = []
        for op in opers:
            n = op.get("name", "")
            s = op.get("skill", 0)
            su = op.get("skill_usage", 0)
            op_info = f"{n}(S{s}/u{su})"
            if n in meta and meta[n]:
                op_info += f"[E{meta[n].get('elite', '?')} Lv{meta[n].get('level', '?')}]"
            op_summaries.append(op_info)

        grp_summaries = [
            f"{g.get('name', '?')}:[{','.join(o.get('name', '') for o in g.get('opers', []) if _is_owned(o.get('name', ''), owned, unowned))}]"
            for g in groups
        ]

        candidates.append(
            {
                "id": cid,
                "views": views,
                "type": content.get("type", "Normal"),
                "stage_name": content.get("stage_name"),
                "difficulty": content.get("difficulty"),
                "title": doc.get("title", ""),
                "details": details,
                "opers": op_summaries,
                "groups": grp_summaries,
                "blacklist": content.get("blacklist", []),
                "missing_ops": missing_ops,
                "missing_groups": missing_groups,
                "actions_count": len(content.get("actions", [])),
            }
        )

    print(
        json.dumps(
            {
                "query_url": url,
                "total_returned": len(raw_items),
                "matched_count": len(candidates),
                "candidates": candidates,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def adapt_copilot_data(
    content: dict[str, Any],
    *,
    stage_id: str | None = None,
    difficulty: int | None = None,
    strip_requirements: bool = True,
    remove_from_groups: dict[str, set[str]] | None = None,
    protected_ops: set[str] | None = None,
    fillers: list[str] | None = None,
    do_fill: bool = True,
) -> dict[str, Any]:
    data = json.loads(json.dumps(content))
    if stage_id is not None:
        data["stage_name"] = stage_id
    if difficulty is not None:
        data["difficulty"] = difficulty

    is_sss = data.get("type") == "SSS"
    remove_map = remove_from_groups or {}
    protected = protected_ops or set()

    opers = data.setdefault("opers", [])
    groups = data.setdefault("groups", [])

    if strip_requirements:
        for op in opers:
            op.pop("requirements", None)

    for grp in groups:
        gname = grp.get("name", "")
        explicit_remove = remove_map.get(gname, set())
        orig_ops = grp.get("opers", [])
        # Remove explicitly excluded ops, and remove protected ops if non-protected alternatives exist
        filtered: list[dict[str, Any]] = []
        non_protected_count = sum(
            1 for o in orig_ops if o.get("name") not in explicit_remove and o.get("name") not in protected
        )
        for op in orig_ops:
            name = op.get("name", "")
            if name in explicit_remove:
                continue
            if name in protected and non_protected_count > 0:
                continue
            if strip_requirements:
                op.pop("requirements", None)
            filtered.append(op)
        grp["opers"] = filtered

    if not is_sss:
        existing_names = {op.get("name") for op in opers if op.get("name")}
        for grp in groups:
            for op in grp.get("opers", []):
                if op.get("name"):
                    existing_names.add(op["name"])

        slots = len(opers) + len(groups)
        if do_fill and fillers:
            for filler in fillers:
                if slots >= 12:
                    break
                if filler and filler not in existing_names:
                    opers.append({"name": filler, "skill": 0, "skill_usage": 0})
                    existing_names.add(filler)
                    slots += 1

        if slots > 12:
            raise ValueError(f"Squad exceeds 12 slots ({slots})")

        actions = data.get("actions", [])
        if not actions:
            raise ValueError("Copilot has empty actions list")
        for idx, act in enumerate(actions):
            atype = act.get("type", "Deploy")
            if atype not in ALLOWED_ACTIONS:
                raise ValueError(f"Disallowed action type at actions[{idx}]: {atype!r}")

    return data


def cmd_adapt(args: argparse.Namespace) -> int:
    if args.input:
        content = json.loads(Path(args.input).read_text(encoding="utf-8"))
    elif args.id is not None:
        resp = _http_get_json(f"{PRTS_BASE}/copilot/get/{args.id}")
        content = json.loads(resp["data"]["content"])
    else:
        raise ValueError("Must provide either --id or --input")

    remove_map: dict[str, set[str]] = {}
    for spec in args.remove_from_group or []:
        if ":" not in spec:
            raise ValueError(f"Invalid --remove-from-group format {spec!r}; expected 'GroupName:Op1,Op2'")
        gname, ops_str = spec.split(":", 1)
        remove_map.setdefault(gname, set()).update(x.strip() for x in ops_str.split(",") if x.strip())

    protected = {x.strip() for x in (args.protected or "").split(",") if x.strip()}
    fillers = [x.strip() for x in (args.fillers or "").split(",") if x.strip()]

    adapted = adapt_copilot_data(
        content,
        stage_id=args.stage_id,
        difficulty=args.difficulty,
        strip_requirements=not args.keep_requirements,
        remove_from_groups=remove_map,
        protected_ops=protected,
        fillers=fillers,
        do_fill=not args.no_fill,
    )

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(adapted, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    summary = {
        "output": str(out_path),
        "stage_name": adapted.get("stage_name"),
        "difficulty": adapted.get("difficulty"),
        "slots": len(adapted.get("opers", [])) + len(adapted.get("groups", [])),
        "opers": [(o.get("name"), o.get("skill", 0), o.get("skill_usage", 0)) for o in adapted.get("opers", [])],
        "groups": [
            (g.get("name"), [(o.get("name"), o.get("skill", 0)) for o in g.get("opers", [])])
            for g in adapted.get("groups", [])
        ],
        "actions_count": len(adapted.get("actions", [])),
        "doc_title": adapted.get("doc", {}).get("title", ""),
        "doc_details": adapted.get("doc", {}).get("details", ""),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="PRTS Plus API client & safe copilot adapter.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_stages = sub.add_parser("stages", help="Resolve internal stage IDs by keyword.")
    p_stages.add_argument("keyword", help="Stage name/code/event keyword (e.g. OS-S-, act56side, 日达诺夫).")
    p_stages.add_argument("--overview", help="Explicit path to MaaResource overview.json.")
    p_stages.add_argument("--remote", action="store_true", help="Force querying remote prts.maa.plus/arknights/level.")
    p_stages.add_argument("--limit", type=int, default=30)

    p_search = sub.add_parser("search", help="Search PRTS Plus copilots and optionally filter by roster.")
    p_search.add_argument("query", help="Stage ID/keyword (or zone name with --sss).")
    p_search.add_argument("--sss", action="store_true", help="Query Stationary Security Service (uses document=).")
    p_search.add_argument("--roster", help="Path to operator roster (.xlsx, .csv, or .json).")
    p_search.add_argument("--unowned", help="Comma-separated unowned operators to exclude.")
    p_search.add_argument("--only-owned", action="store_true", help="Only show copilots with zero missing operators.")
    p_search.add_argument("--limit", type=int, default=15)
    p_search.add_argument("--page", type=int, default=1)
    p_search.add_argument("--order-by", choices=("views", "id"), default="views")
    p_search.add_argument("--show-details", action="store_true", help="Do not truncate doc.details.")

    p_adapt = sub.add_parser("adapt", help="Fetch/read a copilot JSON, adapt safely, and validate actions.")
    p_adapt.add_argument("--id", type=int, help="PRTS Plus copilot ID.")
    p_adapt.add_argument("--input", help="Local copilot JSON file instead of fetching by --id.")
    p_adapt.add_argument("--output", required=True, help="Output path for adapted JSON.")
    p_adapt.add_argument("--stage-id", help="Override stage_name (e.g. act46side_s01).")
    p_adapt.add_argument("--difficulty", type=int, choices=(0, 1, 2, 3), help="1=Normal, 2=Challenge, 3=Both.")
    p_adapt.add_argument("--keep-requirements", action="store_true", help="Keep operator level/elite requirements.")
    p_adapt.add_argument(
        "--remove-from-group",
        action="append",
        help="Remove operators from a named group, e.g. '奶盾:黍' (repeatable).",
    )
    p_adapt.add_argument(
        "--protected",
        help="Comma-separated operators whose skills/modules must not be changed (auto-pruned from groups).",
    )
    p_adapt.add_argument(
        "--fillers",
        help="Comma-separated operators to fill empty squad slots (<12) with skill:0, skill_usage:0.",
    )
    p_adapt.add_argument("--no-fill", action="store_true", help="Skip auto-filling empty slots.")

    args = parser.parse_args()
    if args.cmd == "stages":
        return cmd_stages(args)
    if args.cmd == "search":
        return cmd_search(args)
    if args.cmd == "adapt":
        return cmd_adapt(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
