"""Run emulator/photo_safety_probe.py for S123 (static gate = byte-exact S123 rebuild)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), r'Z:\proshivka\emulator\emulator', r'Z:\proshivka\emulator\tools']
import build_open_gate_s123 as s123  # noqa: E402
sys.modules['build_open_gate_s90'] = s123
import photo_safety_probe  # noqa: E402

raise SystemExit(photo_safety_probe.main())
