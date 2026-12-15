# SPDX-License-Identifier: GPL-2.0-or-later
import unittest

from boot_health import milestones


class BootMilestones(unittest.TestCase):
    def test_absent_observations_are_not_success(self):
        self.assertFalse(any(milestones({}).values()))

    def test_battery_fix_does_not_claim_power_or_display(self):
        status = milestones(dict(settings_restored=1, battery_result=1, setup_state=2,
                                 pending_mask=10, initialization_ready=0, power=0,
                                 lcd={'osd_on': '0x0', 'osd_size': '0x0'}))
        self.assertTrue(status['startup_window_completed'])
        self.assertFalse(status['subsystems_ready'])
        self.assertFalse(status['power_on'])
        self.assertFalse(status['osd_configured'])

    def test_battery_error_result_is_not_ready(self):
        self.assertFalse(milestones({'battery_result': 2})['battery_ready'])


if __name__ == '__main__':
    unittest.main()
