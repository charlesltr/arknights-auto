#!/usr/bin/env python3
"""Parse maa-cli logs to reliably detect silent failures, sanity refunds, and progress.

Never trust maa-cli exit code 0 alone:
  - In `fight` mode, a failed Auto-Deploy exits 0 with `Drops: 理智 × N` and unchanged sanity!
  - In `copilot` mode, `AllTasksCompleted` is printed even after `[ERROR] Copilot Error`.
  - In `daily` multi-task runs (`maa-cli run`), tracks each sub-task's start/completion/error.
  - On EX stages, `[ERROR] TheEX` and `Fight _INVALID_` are known benign warnings.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


def _configure_utf8() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")


BENIGN_PATTERNS = (
    re.compile(r"ERROR\]\s*TheEX\b"),
    re.compile(r"Fight\s+_INVALID_\b"),
)

DAILY_TASK_NAMES = (
    "StartUp",
    "Recruit",
    "Infrast",
    "Mall",
    "Fight",
    "Award",
    "OperBox",
    "Depot",
    "CloseDown",
)


def parse_log(text: str, mode_hint: str = "auto") -> dict[str, Any]:
    task_events: dict[str, str] = {}
    task_order: list[str] = []

    sanities: list[tuple[int, int]] = []
    drops: list[str] = []
    formation_selected: list[str] = []
    steps: list[str] = []
    stages: list[dict[str, str]] = []
    benign_warnings: list[str] = []
    errors: list[str] = []

    completed_fight = False
    completed_copilot = False
    completed_sss = False
    all_tasks_completed = False
    mission_cost: int | None = None

    task_re = re.compile(
        r"\b(" + "|".join(DAILY_TASK_NAMES) + r")\s+(Start|Completed|Failed|Error)\b"
    )

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        m_task = task_re.search(line)
        if m_task:
            tname, tstate = m_task.group(1), m_task.group(2)
            if tname not in task_events:
                task_order.append(tname)
            task_events[tname] = tstate

        m_san = re.search(r"Current sanity:\s*(\d+)\s*/\s*(\d+)", line)
        if m_san:
            sanities.append((int(m_san.group(1)), int(m_san.group(2))))

        m_cost = re.search(r"Mission started\s*\(\d+\s*times,\s*use\s*(\d+)\s*sanity\)", line)
        if m_cost:
            mission_cost = int(m_cost.group(1))

        m_drop = re.search(r"Drops:\s*(.+)$", line)
        if m_drop:
            drops.append(m_drop.group(1).strip())

        m_sel = re.search(r"BattleFormationSelected\s+(.+)$", line)
        if m_sel:
            formation_selected.append(m_sel.group(1).strip())

        m_stage = re.search(r"^\[([^\]]+)\s+INFO\s*\]\s*CurrentStage\s+(.+)$", line)
        if m_stage:
            stages.append({"timestamp": m_stage.group(1).strip(), "stage": m_stage.group(2).strip()})

        m_step = re.search(r"CurrentSteps\s+(.+)$", line)
        if m_step:
            steps.append(m_step.group(1).strip())

        if "Fight Completed" in line:
            completed_fight = True
        if "Copilot Completed" in line:
            completed_copilot = True
        if "SSSCopilot Completed" in line:
            completed_sss = True
        if "AllTasksCompleted" in line:
            all_tasks_completed = True

        if "ERROR]" in line or "GameOffline" in line:
            if any(p.search(line) for p in BENIGN_PATTERNS):
                benign_warnings.append(line)
            else:
                errors.append(line)

    mode = mode_hint
    if mode == "auto":
        if "Adding task [SSSCopilot]" in text or "SSSCopilot Start" in text:
            mode = "sss"
        elif "Adding task [Copilot]" in text or "Copilot Start" in text:
            mode = "copilot"
        elif len(task_order) >= 2 or any(
            t in task_events for t in ("Recruit", "Infrast", "Mall", "Award", "OperBox", "Depot")
        ):
            mode = "daily"
        elif "Fight Start" in text or "Adding task [Fight]" in text:
            mode = "fight"
        else:
            mode = "unknown"

    sanity_before = sanities[0][0] if sanities else None
    sanity_after = sanities[-1][0] if len(sanities) >= 2 else None
    sanity_delta = (sanity_after - sanity_before) if (sanity_before is not None and sanity_after is not None) else None

    sanity_refunded = any("理智" in d for d in drops)
    if mode == "fight":
        completed = completed_fight
    elif mode == "copilot":
        completed = completed_copilot
    elif mode == "sss":
        completed = completed_sss
    elif mode == "daily":
        completed = all_tasks_completed and all(v == "Completed" for v in task_events.values())
    else:
        completed = all_tasks_completed

    if errors or any(v in ("Failed", "Error") for v in task_events.values()):
        exit_hint = "error"
    elif sanity_refunded:
        exit_hint = "defeat_refund"
    elif completed:
        exit_hint = "success"
    else:
        exit_hint = "incomplete"

    tasks_summary = [{"task": t, "status": task_events[t]} for t in task_order]

    return {
        "mode": mode,
        "exit_hint": exit_hint,
        "completed": completed,
        "all_tasks_completed": all_tasks_completed,
        "tasks_summary": tasks_summary,
        "mission_cost": mission_cost,
        "sanity_before": sanity_before,
        "sanity_after": sanity_after,
        "sanity_delta": sanity_delta,
        "sanity_refunded": sanity_refunded,
        "drops": drops,
        "formation_selected": formation_selected,
        "stages": stages,
        "steps_count": len(steps),
        "benign_warnings": benign_warnings,
        "errors": errors,
    }


def main() -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="Analyze maa-cli log files safely.")
    parser.add_argument("--log", required=True, help="Path to maa-cli log file.")
    parser.add_argument("--mode", choices=("auto", "fight", "copilot", "sss", "daily"), default="auto")
    args = parser.parse_args()

    path = Path(args.log)
    text = path.read_text(encoding="utf-8", errors="replace")
    result = parse_log(text, mode_hint=args.mode)
    result["log"] = str(path)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
