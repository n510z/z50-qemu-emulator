"""Run emulator/photo_safety_probe.py for S124 (static gate = byte-exact S124 rebuild)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), r'Z:\proshivka\emulator\emulator', r'Z:\proshivka\emulator\tools']
import build_open_gate_s124 as s124  # noqa: E402
sys.modules['build_open_gate_s90'] = s124
import photo_safety_probe  # noqa: E402

raise SystemExit(photo_safety_probe.main())

