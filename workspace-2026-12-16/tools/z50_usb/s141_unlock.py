"""USB: application mode + a 4 s movie record, then live view off. After this sequence the camera body
buttons (Play) work with USB connected (owner, 2026-11-12, after the S139 record sessions)."""
import time
from z50_ptp import WpdCamera

with WpdCamera(require_vid='vid_04b0&pid_0444') as cam:
    print('set D1F0=1', hex(cam.write(0x1016, (0xd1f0,), b'\x01')[0]), flush=True)
    time.sleep(2)
    print('StartLiveView', hex(cam.send(0x9201)[0]), flush=True)
    time.sleep(3)
    code, params = cam.send(0x920a)
    print('StartMovieRecord', hex(code), flush=True)
    if code == 0x2001:
        time.sleep(4)
        print('EndMovieRecord', hex(cam.send(0x920b)[0]), flush=True)
        time.sleep(5)
    print('EndLiveView', hex(cam.send(0x9202)[0]), flush=True)
