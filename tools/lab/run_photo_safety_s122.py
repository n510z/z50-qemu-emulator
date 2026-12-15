"""Run emulator/photo_safety_probe.py for S122 without editing the project tree.

photo_safety_probe dispatches the exact-rebuild check by manifest step and sends unknown
steps to build_open_gate_s90; here that slot is filled with the S122 builder so the static
gate is the byte-exact S122 rebuild (raw == build_open_gate_s122.build()).
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), r'Z:\proshivka\emulator\emulator', r'Z:\proshivka\emulator\tools']
import build_open_gate_s122 as s122  # noqa: E402
sys.modules['build_open_gate_s90'] = s122
import photo_safety_probe  # noqa: E402

raise SystemExit(photo_safety_probe.main())
