"""Autonomous polling-sensor probe: no guest calls or RAM writes."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'emulator'))
from session_z50 import Session
import z50_input

root = Path(__file__).resolve().parents[2]
s = Session('probe-s159-i2c', firmware=root/'firmware/extracted/z50-eg-stock.bin',
            device_env={**z50_input.camera_status_env(), 'Z50_ORIENTATION_MODEL': '1',
                        'Z50_ORIENTATION_TRACE': '1'})
try:
    s.run_to(0x10035708, seconds=240)
    s.run_for(30)
    result = dict(orientation=s.remote.memory(0xc1808efc, 0x34).hex(),
                  samples=s.remote.memory(0xc1d49ac4, 0x94).hex(),
                  pending=s.remote.memory(0xc18bea9c,4).hex(),
                  power=list(z50_input.power_state(s)), lcd=z50_input.lcd(s),
                  provenance=s.provenance, devices_log=str(s.out/'devices.log'))
finally:
    s.close()
(root/'reports/probe-s159-i2c.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k != 'provenance'}))
