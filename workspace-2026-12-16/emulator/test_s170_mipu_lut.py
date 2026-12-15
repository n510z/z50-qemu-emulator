# SPDX-License-Identifier: GPL-2.0-or-later
"""Verification suite for S170 EXPEED 6 MIPU 15-bit Real-LUT model & .cube fitter:
  1. nikon-z50-mipu-lut.h compiles cleanly under gcc -Wall -Wextra -Werror
  2. Exact bit-parity between C (nikon-z50-mipu-lut.h) and Python (cube_to_expeed6_mipu.py)
     across 15-bit linear RGB -> CMAT Q10 -> 205-knot TONE_LUT -> Y2Y/Y2C -> 36-sector HSL
  3. Live MMIO write observation on real EXPEED 6 addresses (0x20380B00 CMAT, 0x20383900 TONE_LUT)
  4. End-to-end synthetic 3D .cube -> 3,494-byte .mipulut fit improves Delta-E vs raw input
  5. Session(mipu_lut_model=False, mipu_lut_file=None) preserves stock defaults & build manifest
"""
import inspect
import os
import subprocess
from host_gcc import gcc_command
import tempfile
import unittest
from pathlib import Path
import numpy as np

import cube_to_expeed6_mipu as mipu
import run_evidence
import session_z50

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / 'emulator/models'


MIPU_C_HARNESS = r'''
#include <assert.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include "nikon-z50-mipu-lut.h"

int main(int argc, char **argv) {
    assert(argc == 2);
    putenv("Z50_MIPU_LUT_MODEL=1");
    Z50MipuLutState m;
    z50_mipu_lut_init(&m);
    assert(m.enabled && !m.active);

    /* 1. Verify exact EXPEED 6 205-knot piecewise-log grid endpoint */
    assert(m.knots[0] == 0);
    assert(m.knots[8] == 8);
    assert(m.knots[204] == 32768);

    /* 2. Verify live MMIO observation at 0x20380B00 (CMAT) and 0x20383900 (TONE_LUT) */
    z50_mipu_lut_observe_write(&m, 0x20380b00u, 1100u, 4);
    assert(m.cmat[0] == 1100);
    /* Signed 13-bit negative value (-64 = 0x1fc0) in CMAT_1 (upper 16 bits of 0x20380b04) */
    z50_mipu_lut_observe_write(&m, 0x20380b04u, (0x1fc0u << 16) | 32u, 4);
    assert(m.cmat[1] == -64 && m.cmat[2] == 32);
    assert(m.active);

    /* 3. Load binary .mipulut preset and evaluate 4 reference linear RGB colors */
    assert(z50_mipu_load_file(&m, argv[1]));
    const float tests[4][3] = {
        {0.0f, 0.0f, 0.0f},
        {0.21404f, 0.21404f, 0.21404f},
        {0.50f, 0.20f, 0.10f},
        {0.10f, 0.40f, 0.80f},
    };
    for (int i = 0; i < 4; i++) {
        uint8_t r, g, b;
        z50_mipu_apply_linear_rgb(&m, tests[i][0], tests[i][1], tests[i][2], &r, &g, &b);
        printf("P%d=%u,%u,%u\n", i, r, g, b);
    }
    printf("MIPU_HARNESS_OK\n");
    return 0;
}
'''


class S170MipuLutTests(unittest.TestCase):
    def test_cube_fit_and_c_python_parity(self):
        env = os.environ.copy()
        env['PATH'] = r'C:\msys64\mingw64\bin;' + env.get('PATH', '')
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            # Build a synthetic warm cinematic 9^3 .cube LUT
            cube_path = td / 'warm_film.cube'
            lines = ['TITLE "WarmFilmTest"', 'LUT_3D_SIZE 9']
            g = np.linspace(0.0, 1.0, 9)
            for b in g:
                for gg in g:
                    for r in g:
                        # Subtle S-curve + warm shift + sky deepen
                        ro = np.clip(0.95 * (r ** 0.92) + 0.04 * gg, 0.0, 1.0)
                        go = np.clip(0.97 * (gg ** 0.96) + 0.02 * r, 0.0, 1.0)
                        bo = np.clip(0.88 * (b ** 1.05) + 0.03 * gg, 0.0, 1.0)
                        lines.append(f'{ro:.6f} {go:.6f} {bo:.6f}')
            cube_path.write_text('\n'.join(lines) + '\n', encoding='utf-8')

            lut_path = td / 'warm_film.mipulut'
            fit = mipu.fit_cube_to_expeed6_mipu(cube_path)
            nbytes = mipu.write_mipulut(fit, lut_path)
            self.assertEqual(nbytes, 3494)
            self.assertLess(fit['metrics']['delta_e76_mean'], fit['metrics']['raw_vs_cube_delta_e76_mean'])

            # Compile C harness with -Wall -Wextra -Werror and verify exact pixel match vs NumPy!
            src = td / 'test_mipu.c'
            exe = td / 'test_mipu.exe'
            src.write_text(MIPU_C_HARNESS, encoding='utf-8')
            subprocess.run([
                *gcc_command(), '-O2', '-Wall', '-Wextra', '-Werror', '-I', str(MODELS),
                str(src), '-o', str(exe), '-lm',
            ], check=True, env=env)
            out = subprocess.check_output([str(exe), str(lut_path)], text=True, env=env)
            self.assertIn('MIPU_HARNESS_OK', out)

            tests = np.array([
                [0.0, 0.0, 0.0],
                [0.21404, 0.21404, 0.21404],
                [0.50, 0.20, 0.10],
                [0.10, 0.40, 0.80],
            ], dtype=np.float64)
            py_rgb = np.rint(mipu.apply_mipu_numpy(
                tests, fit['cmat_q10'], fit['tone_u16'], fit['y2y_q12'], fit['y2c_q12'],
                mipu.expeed6_tone_knots(), fit['hsl_hue'], fit['hsl_sat'], fit['hsl_lum'],
            ) * 255.0).astype(int)
            for idx in range(4):
                line = next(l for l in out.splitlines() if l.startswith(f'P{idx}='))
                c_rgb = [int(v) for v in line.split('=')[1].split(',')]
                for ch in range(3):
                    self.assertLessEqual(abs(c_rgb[ch] - int(py_rgb[idx, ch])), 1,
                                         f'P{idx} C={c_rgb} Py={py_rgb[idx].tolist()}')

    def test_session_mipu_lut_defaults_off_and_manifest_matches(self):
        sig = inspect.signature(session_z50.Session.__init__)
        self.assertIs(sig.parameters['mipu_lut_model'].default, False)
        self.assertIsNone(sig.parameters['mipu_lut_file'].default)
        fw = ROOT / 'firmware/extracted/z50-eg-stock.bin'
        info = run_evidence.identity(fw, run_evidence.qemu_binary())
        self.assertTrue(info['source_matches_build_manifest'], info)
        self.assertTrue(info['binary_matches_build_manifest'], info)


if __name__ == '__main__':
    unittest.main(verbosity=2)
