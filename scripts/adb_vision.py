#!/usr/bin/env python3
"""Portable ADB interaction & OpenCV UI detector for Arknights automation.

Avoids Windows PowerShell binary PNG pipe corruption (uses /sdcard + adb pull),
scales reference coordinates cleanly across device resolutions, enforces slow
inertial-free swipes by default, and detects stage cards / blue buttons / class bars.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import time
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


def _find_adb(explicit: str | None) -> str:
    if explicit and _safe_is_file(Path(explicit)):
        return explicit
    env_adb = os.environ.get("ADB_PATH")
    if env_adb and _safe_is_file(Path(env_adb)):
        return env_adb
    # Prefer emulator-bundled adb on Windows if present (MuMu / LDPlayer / BlueStacks / Nox / MEmu)
    if platform.system() == "Windows":
        for env_key, rel_bins in (
            ("MUMU_DIR", ("adb.exe",)),
            ("LDPLAYER_DIR", ("adb.exe",)),
            ("BLUESTACKS_DIR", ("HD-Adb.exe",)),
            ("NOX_DIR", ("nox_adb.exe", "adb.exe")),
            ("MEMU_DIR", ("adb.exe",)),
        ):
            base = os.environ.get(env_key)
            if base:
                for rel in rel_bins:
                    p = Path(base) / rel
                    if _safe_is_file(p):
                        return str(p)
        for drive in ("C:", "D:", "E:", "F:"):
            for sub in (
                "Program Files/Netease/MuMu/nx_main/adb.exe",
                "Program Files/Netease/MuMuPlayer-12.0/shell/adb.exe",
                "Program Files/Netease/MuMuPlayerGlobal-12.0/shell/adb.exe",
                "LDPlayer/LDPlayer9/adb.exe",
                "leidian/LDPlayer9/adb.exe",
                "LDPlayer/LDPlayer5/adb.exe",
                "LDPlayer/LDPlayer4.0/adb.exe",
                "Program Files/BlueStacks_nxt/HD-Adb.exe",
                "Program Files/BlueStacks_nxt_cn/HD-Adb.exe",
                "Program Files/Nox/bin/nox_adb.exe",
                "Program Files (x86)/Nox/bin/nox_adb.exe",
                "Program Files/Microvirt/MEmu/adb.exe",
                "Microvirt/MEmu/adb.exe",
            ):
                p = Path(f"{drive}/{sub}")
                if _safe_is_file(p):
                    return str(p)
    found = shutil.which("adb")
    if found:
        return found
    raise FileNotFoundError("Could not locate adb executable; pass --adb <path> or set ADB_PATH.")


def _resolve_serial(adb: str, explicit: str | None) -> str:
    if explicit:
        return explicit
    proc = subprocess.run([adb, "devices"], capture_output=True, text=True, encoding="utf-8", timeout=10)
    if proc.returncode != 0:
        raise RuntimeError(f"adb devices failed: {proc.stderr or proc.stdout}")
    online = []
    for line in proc.stdout.splitlines()[1:]:
        parts = line.strip().split()
        if len(parts) >= 2 and parts[1] == "device":
            online.append(parts[0])
    if len(online) == 1:
        return online[0]
    if not online:
        raise RuntimeError("No online ADB devices found. Connect your emulator first.")
    raise RuntimeError(f"Multiple ADB devices online ({online}); specify --serial <addr>.")


def _get_landscape_size(adb: str, serial: str) -> tuple[int, int]:
    proc = subprocess.run(
        [adb, "-s", serial, "shell", "wm", "size"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=8,
    )
    m = re.search(r"(\d+)x(\d+)", proc.stdout)
    if not m:
        raise RuntimeError(f"Unable to parse wm size output: {proc.stdout!r}")
    w, h = int(m.group(1)), int(m.group(2))
    return max(w, h), min(w, h)


def _scale_xy(x: int, y: int, ref: str | None, adb: str, serial: str) -> tuple[int, int]:
    if not ref:
        return x, y
    m = re.fullmatch(r"(\d+)x(\d+)", ref.strip())
    if not m:
        raise ValueError(f"Invalid --ref resolution {ref!r}; expected WxH like 1920x1080.")
    rw, rh = int(m.group(1)), int(m.group(2))
    dw, dh = _get_landscape_size(adb, serial)
    return round(x * dw / rw), round(y * dh / rh)


def _png_dimensions(path: Path) -> tuple[int, int] | None:
    data = path.read_bytes()[:24]
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return None
    w, h = struct.unpack(">II", data[16:24])
    return w, h


def cmd_screencap(args: argparse.Namespace) -> int:
    adb = _find_adb(args.adb)
    serial = _resolve_serial(adb, args.serial)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    remote = "/sdcard/arknights_auto_cap.png"

    p1 = subprocess.run([adb, "-s", serial, "shell", "screencap", "-p", remote], capture_output=True, text=True, timeout=15)
    if p1.returncode != 0:
        raise RuntimeError(f"screencap failed: {p1.stderr or p1.stdout}")
    p2 = subprocess.run([adb, "-s", serial, "pull", remote, str(out)], capture_output=True, text=True, timeout=15)
    if p2.returncode != 0:
        raise RuntimeError(f"adb pull failed: {p2.stderr or p2.stdout}")

    dims = _png_dimensions(out)
    if dims is None:
        raise RuntimeError(f"Captured file {out} is not a valid PNG!")
    print(json.dumps({"ok": True, "serial": serial, "path": str(out), "width": dims[0], "height": dims[1]}, ensure_ascii=False))
    return 0


def cmd_tap(args: argparse.Namespace) -> int:
    adb = _find_adb(args.adb)
    serial = _resolve_serial(adb, args.serial)
    tx, ty = _scale_xy(args.x, args.y, args.ref, adb, serial)
    proc = subprocess.run([adb, "-s", serial, "shell", "input", "tap", str(tx), str(ty)], capture_output=True, text=True, timeout=10)
    if proc.returncode != 0:
        raise RuntimeError(f"adb tap failed: {proc.stderr or proc.stdout}")
    if args.wait > 0:
        time.sleep(args.wait)
    print(json.dumps({"ok": True, "serial": serial, "x": tx, "y": ty, "waited": args.wait}, ensure_ascii=False))
    return 0


def cmd_swipe(args: argparse.Namespace) -> int:
    adb = _find_adb(args.adb)
    serial = _resolve_serial(adb, args.serial)
    x1, y1 = _scale_xy(args.x1, args.y1, args.ref, adb, serial)
    x2, y2 = _scale_xy(args.x2, args.y2, args.ref, adb, serial)
    proc = subprocess.run(
        [adb, "-s", serial, "shell", "input", "swipe", str(x1), str(y1), str(x2), str(y2), str(args.duration)],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"adb swipe failed: {proc.stderr or proc.stdout}")
    if args.wait > 0:
        time.sleep(args.wait)
    print(
        json.dumps(
            {"ok": True, "serial": serial, "from": [x1, y1], "to": [x2, y2], "duration_ms": args.duration, "waited": args.wait},
            ensure_ascii=False,
        )
    )
    return 0


def _import_cv():
    try:
        import cv2
        import numpy as np
        return cv2, np
    except ImportError as exc:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": f"OpenCV/NumPy required for this subcommand ({exc}). Install with: pip install opencv-python numpy",
                },
                ensure_ascii=False,
            )
        )
        raise SystemExit(2)


def _read_image_bgr(cv2, np, path: Path):
    data = np.fromfile(str(path), dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        raise RuntimeError(f"Failed to read image: {path}")
    return img


def cmd_detect_stages(args: argparse.Namespace) -> int:
    cv2, np = _import_cv()
    img = _read_image_bgr(cv2, np, Path(args.image))
    ih, iw = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    thresh = args.threshold if args.threshold is not None else (235 if args.mode == "bright" else 210)
    mask = (gray > thresh).astype(np.uint8) * 255
    num_labels, _, stats, centroids = cv2.connectedComponentsWithStats(mask)

    min_w = round(iw * (0.065 if args.mode == "dark" else 0.05))
    max_w = round(iw * (0.14 if args.mode == "dark" else 0.21))
    min_h = round(ih * 0.023)
    max_h = round(ih * 0.093)
    min_fill = 0.70 if args.mode == "dark" else 0.72

    boxes: list[dict[str, Any]] = []
    for i in range(1, num_labels):
        x, y, w, h, area = [int(v) for v in stats[i]]
        if not (min_w <= w <= max_w and min_h <= h <= max_h):
            continue
        fill = area / float(w * h)
        if fill < min_fill:
            continue
        cx, cy = round(float(centroids[i][0])), round(float(centroids[i][1]))
        boxes.append({"cx": cx, "cy": cy, "x": x, "y": y, "w": w, "h": h, "fill_ratio": round(fill, 3)})

    boxes.sort(key=lambda b: (b["cx"], b["cy"]))
    print(json.dumps({"ok": True, "image_size": [iw, ih], "mode": args.mode, "threshold": thresh, "boxes": boxes}, ensure_ascii=False, indent=2))
    return 0


def cmd_detect_blue(args: argparse.Namespace) -> int:
    cv2, np = _import_cv()
    img = _read_image_bgr(cv2, np, Path(args.image))
    ih, iw = img.shape[:2]
    b, g, r = img[:, :, 0], img[:, :, 1], img[:, :, 2]
    mask = ((b > 140) & (g > 70) & (r < 60)).astype(np.uint8) * 255
    num_labels, _, stats, centroids = cv2.connectedComponentsWithStats(mask)

    buttons: list[dict[str, Any]] = []
    for i in range(1, num_labels):
        x, y, w, h, area = [int(v) for v in stats[i]]
        if w >= args.min_w and h >= args.min_h:
            buttons.append(
                {
                    "cx": round(float(centroids[i][0])),
                    "cy": round(float(centroids[i][1])),
                    "x": x,
                    "y": y,
                    "w": w,
                    "h": h,
                    "area": area,
                }
            )
    buttons.sort(key=lambda item: item["area"], reverse=True)

    # Detect split-wing ribbon buttons (e.g. SSS 确认选择 with dark center label)
    paired_ribbons: list[dict[str, Any]] = []
    for i in range(len(buttons)):
        for j in range(i + 1, len(buttons)):
            a, b_btn = buttons[i], buttons[j]
            if abs(a["cy"] - b_btn["cy"]) <= round(ih * 0.02) and abs(a["h"] - b_btn["h"]) <= round(ih * 0.02):
                left, right = (a, b_btn) if a["cx"] < b_btn["cx"] else (b_btn, a)
                gap = right["x"] - (left["x"] + left["w"])
                if round(iw * 0.03) <= gap <= round(iw * 0.16):
                    paired_ribbons.append(
                        {
                            "cx": (left["cx"] + right["cx"]) // 2,
                            "cy": (left["cy"] + right["cy"]) // 2,
                            "left_x": left["x"],
                            "right_x": right["x"] + right["w"],
                        }
                    )

    print(
        json.dumps(
            {"ok": True, "image_size": [iw, ih], "buttons": buttons, "paired_ribbons": paired_ribbons},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_detect_classbar(args: argparse.Namespace) -> int:
    cv2, np = _import_cv()
    img = _read_image_bgr(cv2, np, Path(args.image))
    ih, iw = img.shape[:2]
    x_start = round(iw * 0.935)
    strip = cv2.cvtColor(img[:, x_start:iw], cv2.COLOR_BGR2GRAY)
    row_max = strip.max(axis=1)

    segments: list[dict[str, int]] = []
    in_seg = False
    seg_start = 0
    for y_idx, val in enumerate(row_max):
        if val > 120 and not in_seg:
            in_seg = True
            seg_start = y_idx
        elif val <= 120 and in_seg:
            in_seg = False
            if y_idx - seg_start > 10:
                segments.append({"cx": (x_start + iw) // 2, "cy": (seg_start + y_idx) // 2, "y_start": seg_start, "y_end": y_idx})
    if in_seg and ih - seg_start > 10:
        segments.append({"cx": (x_start + iw) // 2, "cy": (seg_start + ih) // 2, "y_start": seg_start, "y_end": ih})

    print(json.dumps({"ok": True, "image_size": [iw, ih], "segments": segments}, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="Portable ADB & OpenCV vision helper for Arknights.")
    parser.add_argument("--adb", help="Path to adb executable (auto-detected if omitted).")
    parser.add_argument("--serial", help="ADB device serial (auto-selected if exactly 1 device connected).")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_cap = sub.add_parser("screencap", help="Capture lossless PNG via /sdcard + adb pull.")
    p_cap.add_argument("--out", required=True, help="Local output PNG path.")

    p_tap = sub.add_parser("tap", help="Tap coordinates (with optional --ref resolution scaling).")
    p_tap.add_argument("x", type=int)
    p_tap.add_argument("y", type=int)
    p_tap.add_argument("--ref", help="Reference WxH resolution (e.g. 1920x1080) to scale from.")
    p_tap.add_argument("--wait", type=float, default=0.0, help="Seconds to sleep after tap.")

    p_sw = sub.add_parser("swipe", help="Slow inertial-free swipe (default 800ms + 1.5s settle).")
    p_sw.add_argument("x1", type=int)
    p_sw.add_argument("y1", type=int)
    p_sw.add_argument("x2", type=int)
    p_sw.add_argument("y2", type=int)
    p_sw.add_argument("--duration", type=int, default=800)
    p_sw.add_argument("--ref", help="Reference WxH resolution (e.g. 1920x1080) to scale from.")
    p_sw.add_argument("--wait", type=float, default=1.5)

    p_st = sub.add_parser("detect-stages", help="Detect stage boxes on event map via OpenCV.")
    p_st.add_argument("--image", required=True)
    p_st.add_argument("--mode", choices=("bright", "dark"), default="bright")
    p_st.add_argument("--threshold", type=int)

    p_bl = sub.add_parser("detect-blue", help="Detect blue action buttons / active tabs via OpenCV.")
    p_bl.add_argument("--image", required=True)
    p_bl.add_argument("--min-w", type=int, default=60)
    p_bl.add_argument("--min-h", type=int, default=20)

    p_cb = sub.add_parser("detect-classbar", help="Detect right-side class filter icons in SSS quick squad.")
    p_cb.add_argument("--image", required=True)

    args = parser.parse_args()
    handlers = {
        "screencap": cmd_screencap,
        "tap": cmd_tap,
        "swipe": cmd_swipe,
        "detect-stages": cmd_detect_stages,
        "detect-blue": cmd_detect_blue,
        "detect-classbar": cmd_detect_classbar,
    }
    return handlers[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
