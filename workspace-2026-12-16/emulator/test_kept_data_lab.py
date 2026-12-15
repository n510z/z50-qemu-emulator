import unittest
from kept_data_lab import (ROOT, load_image, decode_and_dispatch, notification_boundary,
                           READY_EVENT, FAILURE_EVENT, PROPERTY_SET, FLAG_SET)
from storage_probe import call_argument


class KeptDataContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = load_image(ROOT / 'firmware/extracted/z50-eg-stock.bin')

    def test_initial_packet_status_selects_ready_or_failure(self):
        for status, expected in [(0, [FAILURE_EVENT]),
                                 (1, [0x03020005, READY_EVENT]),
                                 (2, [FAILURE_EVENT])]:
            with self.subTest(status=status):
                result = decode_and_dispatch(self.image, status)
                self.assertEqual(result['decoded_type'], 3)
                self.assertEqual([int(n['event'], 16) for n in result['notifications']], expected)

    def test_oversized_body_never_reaches_client(self):
        result = decode_and_dispatch(self.image, 1, 241)
        self.assertEqual(result['verdict'], 'native_decoder_rejected')
        self.assertEqual(result['notifications'], [])

    def test_ready_requests_property_write_failure_only_sets_flag(self):
        ready = notification_boundary(self.image, READY_EVENT)
        failed = notification_boundary(self.image, FAILURE_EVENT)
        self.assertEqual(ready['boundaries'][0]['pc'], hex(PROPERTY_SET))
        self.assertEqual(ready['boundaries'][0]['args'][:3], ['0x3400', '0x1', '0x1'])
        self.assertEqual(failed['boundaries'][0]['pc'], hex(FLAG_SET))
        self.assertEqual(failed['boundaries'][0]['args'][1], '0x100')
        self.assertFalse(ready['property_write_executed'])
        self.assertFalse(ready['movie_written'])
        self.assertIsNone(ready['recording_started'])

    def test_unrelated_notification_does_not_mark_ready(self):
        result = notification_boundary(self.image, 0x03020009)
        self.assertEqual(result['boundaries'], [])

    def test_scratch_offset(self):
        self.assertEqual(call_argument('S+0xf0'), ('scratch', 240))
        self.assertEqual(call_argument('S'), ('scratch', 0))
        self.assertEqual(call_argument('0x3400'), 0x3400)
        with self.assertRaises(ValueError):
            call_argument('S+-1')


if __name__ == '__main__':
    unittest.main()
