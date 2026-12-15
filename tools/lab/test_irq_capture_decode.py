import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
from read_s77_irq import decode,load_sequence_capture

ROOT=Path(__file__).resolve().parents[1]


class IrqCaptureTests(unittest.TestCase):
    def fixture(self,folder,build='S78'):
        ovr=bytearray(64);struct.pack_into('<I',ovr,0,0x5452564f);struct.pack_into('<I',ovr,52,1)
        if build=='S79':struct.pack_into('<I',ovr,48,1)
        log=struct.pack('<4I',1,0x8000,0x08dc03a0,0x08dc0386)+bytes(624)
        blocks={}
        for name,value in [('override_before',ovr),('irq_log',log),('override_after',ovr)]:
            (folder/f'irq-before-stop-{name}.bin').write_bytes(value)
            blocks[name]=dict(complete=True,length=len(value),sha256=hashlib.sha256(value).hexdigest())
        report=dict(outcome='error',stop_acknowledged=False,firmware_identity=dict(matches=[build]),
                    snapshots=[dict(stage='irq-before-stop',mode_stable=True,started=1,finished=2,blocks=blocks)])
        (folder/'report.json').write_text(json.dumps(report),encoding='utf8')
        return ovr,log

    def test_s79_prestart_is_verified_and_decoded(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'.tmp') as tmp:
            folder=Path(tmp);self.fixture(folder,'S79')
            value=struct.pack('<16I',0x31524550,0x100e1779,*range(14))
            (folder/'irq-before-stop-prestart.bin').write_bytes(value)
            report=json.loads((folder/'report.json').read_text(encoding='utf8'))
            report['snapshots'][0]['blocks']['prestart']=dict(complete=True,length=64,sha256=hashlib.sha256(value).hexdigest())
            (folder/'report.json').write_text(json.dumps(report),encoding='utf8')
            result=load_sequence_capture(folder)['prestart']
            self.assertTrue(result['available']);self.assertEqual(result['units'][1]['0x224'],'0xd')
            (folder/'irq-before-stop-prestart.bin').write_bytes(bytes(64))
            with self.assertRaisesRegex(ValueError,'integrity'):load_sequence_capture(folder)

    def test_stop_failure_does_not_discard_completed_irq_evidence(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'.tmp') as tmp:
            folder=Path(tmp);self.fixture(folder)
            result=load_sequence_capture(folder)
            self.assertEqual(result['firmware_match'],'S78')
            self.assertEqual(result['sequence_outcome'],'error')
            self.assertFalse(result['stop_acknowledged'])
            self.assertTrue(result['entries'][-1]['potentially_partial'])
            self.assertEqual(result['hardware_fault_cause'],'unknown')

    def test_corrupted_log_is_rejected(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'.tmp') as tmp:
            folder=Path(tmp);self.fixture(folder)
            (folder/'irq-before-stop-irq_log.bin').write_bytes(bytes(640))
            with self.assertRaisesRegex(ValueError,'integrity'):load_sequence_capture(folder)

    def test_uninitialized_override_is_not_an_irq_log(self):
        with self.assertRaisesRegex(ValueError,'magic'):decode(bytes(64),bytes(640),bytes(64))


if __name__=='__main__':unittest.main()
