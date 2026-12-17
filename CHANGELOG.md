# Changelog

All notable changes to `arknights-auto` will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-18

### Added
- **Agent Skill Core (`SKILL.md`)**: Pre-flight confirmation checklist, five hard resource/verification guardrails, guided dependency provisioning loop (Step 0), and 4 execution routes (Routes A–D).
- **Multi-Emulator & Guided Provisioning (`scripts/env_check.py`, `references/setup-and-connection.md`)**:
  - Auto-discovery for MuMu (v5/12/6), LDPlayer, BlueStacks (with dynamic `bluestacks.conf` port parsing), Nox, MEmu, WSA, macOS PlayCover, Linux emulators, and physical Android devices.
  - Structured `readiness` output (`missing_required` / `missing_optional`), available installer detection, cross-client `MaaMCP` registration detection, and `--print-profile` `default.toml` generator.
- **Daily Routine & Unattended Cron Support (`scripts/daily_task.py`, `references/daily-routine.md`)**:
  - Generates and `--dry-run` validates `maa-cli` `tasks/*.toml` (`StartUp`, `Recruit`, `Infrast`, `Mall`, `Annihilation`, `Fight`, `Award`, `OperBox`, `Depot`, `CloseDown`), queries open stages via `maa-cli activity`, enforces `stone = 0` & `expiring_medicine` separation, and documents Antigravity/OS scheduled cron patterns plus `roguelike` / `paradoxcopilot`.
- **PRTS Plus Client & Safe Adapter (`scripts/prts_copilot.py`, `references/prts-copilot-guide.md`)**:
  - Resolves stage IDs from `Arknights-Tile-Pos/overview.json` or `prts.maa.plus`, searches normal/SSS (`document=`) copilots, parses `.xlsx`/`.csv`/`.json` operator rosters with stdlib only, strips requirements, protects specified operators from group skill overrides, safely fills `< 12` squads (`skill: 0, skill_usage: 0`), and enforces `ALLOWED_ACTIONS`.
- **ADB & OpenCV Vision Helper (`scripts/adb_vision.py`)**:
  - Lossless `/sdcard` + `adb pull` screenshots, resolution-scaled taps and inertial-free `800ms` swipes, plus OpenCV detectors for bright/dark stage boxes, blue confirm/ribbon buttons, and SSS right-side class filter bars.
- **Log Verifier (`scripts/parse_maa_log.py`)**:
  - Parses `fight`, `copilot`, `sss`, and multi-task `daily` logs; catches silent `maa-cli fight` defeats (`Drops: 理智 × N`) and distinguishes benign EX warnings (`ERROR] TheEX`, `Fight _INVALID_`).
- **Playbooks & Troubleshooting (`references/workflows.md`, `references/troubleshooting.md`)**:
  - End-to-end playbooks for Event S/EX + Challenge stages, Rerun Event sanity exhaustion, SSS zones, and 13 documented real-world failure fixes.
