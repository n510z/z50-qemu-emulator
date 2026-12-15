/* SPDX-License-Identifier: GPL-2.0-or-later
 * Z50 scene coordinates for movie inputs. The S189 test scene represents
 * the 3728 rows [32,3760) in sensor coordinates. These are model bounds,
 * not a measurement of the clean area of a real sensor.
 */
#ifndef NIKON_Z50_READOUT_H
#define NIKON_Z50_READOUT_H

#include <stdbool.h>
#include <stdint.h>

enum { Z50_SCENE_Y0 = 32, Z50_SCENE_ROWS = 3728 };

/* ch8 register 0, payload offsets 10/12. Only known direct movie windows
 * or the full scene control. Reject photo LV and stale height/start pairs.
 * The 3780-row wire window contains margins outside the supplied scene;
 * only an explicit downstream crop can map that window into the image. */
static inline bool z50_readout_span(unsigned sensor_y0, unsigned sensor_rows,
                                    unsigned *top, unsigned *rows)
{
    if (!top || !rows || top == rows) {
        return false;
    }
    if (sensor_y0 == 308 && (sensor_rows == 1058 || sensor_rows == 3174)) {
        /* S112 modes 15 and 13. FHD transmits one row per three. */
        *top = sensor_y0 - Z50_SCENE_Y0;
        *rows = sensor_rows == 1058 ? 3 * sensor_rows : sensor_rows;
        return true;
    }
    if (sensor_y0 == Z50_SCENE_Y0 && sensor_rows == Z50_SCENE_ROWS) {
        *top = 0;
        *rows = sensor_rows;
        return true;
    }
    return false;
}

/* Full-resolution ch8 -> T2 -> ISP row 5. See mv10/apps/live/profiles.py,
 * c2.py, og_geometry.py and reports/20261120-044334-c2b-*-s26-p660.json.
 * off_y is in half-resolution coordinates, crop_h in T2 output lines.
 * No filter support is added to the visible field. Caller checks T2's
 * output size, row 5 selection and the downstream destination geometry.
 * Never apply the ISP crop twice (e.g. also as a scaler origin).
 */
static inline bool z50_readout_window(unsigned sensor_y0, unsigned sensor_rows,
                                    unsigned step_num, unsigned step_den,
                                    unsigned off_y, unsigned crop_h,
                                    unsigned guard_rows,
                                    unsigned *top, unsigned *rows)
{
    bool full = sensor_rows == Z50_SCENE_ROWS && !(sensor_y0 & 1) && sensor_y0 <= 38;
    bool tall = sensor_rows == 3780 && sensor_y0 <= 38 && sensor_y0 % 12 == 2;
    bool uhd = sensor_rows == 3174 && sensor_y0 == 308;
    if ((!full && !tall && !uhd) || !top || !rows || top == rows ||
        !step_num || !step_den || step_num > UINT16_MAX || step_den > 0x7fff ||
        step_num < step_den || !crop_h || crop_h > sensor_rows || off_y > sensor_rows / 2) {
        return false;
    }
    /* Carry the rational scale through both edges, validating the original
     * interval before rounding either edge to the nearest scene row. */
    uint64_t begin = (uint64_t)(2 * off_y) * step_num;
    uint64_t end = begin + (uint64_t)crop_h * step_num;
    if (end > (uint64_t)sensor_rows * step_den) {
        return false;
    }
    begin += (uint64_t)sensor_y0 * step_den;
    end += (uint64_t)sensor_y0 * step_den;
    /* S197 IMP Y=2: first sample 26 + 4*7/5 = 31.6 rounds to
     * scene row 32. Permit sub-half-row phase only with explicit IMP
     * guards. Never clamp, pad or extrapolate a negative row. */
    uint64_t origin = (uint64_t)Z50_SCENE_Y0 * step_den;
    if ((begin < origin && (!tall || guard_rows != 2 ||
                            (origin - begin)*2 >= step_den)) ||
        guard_rows > 2 ||
        end > (uint64_t)(Z50_SCENE_Y0 + Z50_SCENE_ROWS + guard_rows) * step_den) {
        return false;
    }
    unsigned first = (unsigned)((begin + step_den / 2) / step_den);
    unsigned stop = (unsigned)((end + step_den / 2) / step_den);
    *top = first - Z50_SCENE_Y0;
    *rows = stop - first;
    return true;
}

static inline bool z50_readout_crop(unsigned start, unsigned rows, unsigned num,
                                    unsigned den, unsigned off, unsigned height,
                                    unsigned *top, unsigned *count)
{
    return z50_readout_window(start, rows, num, den, off, height, 0, top, count);
}

/* WI C2: IMP +0x400 is y:h, +0x40c is w:x. Both captures retain
 * a two-pixel border on each side. DSC_0306/0307 have identical
 * top edges despite different ISP offY. WI programs IMP0 before initial
 * preload. Require IMP1 to agree once its rectangle has been written.
 * Up to two wire rows below the scene can be blanked by the renderer. */
static inline bool z50_imp_movie_origin(const uint32_t *a, const uint32_t *b,
                                       const uint32_t *cfg, unsigned *x, unsigned *y)
{
    uint32_t size = a[0x48/4], vert = a[0x400/4], horiz = a[0x40c/4];
    unsigned left = horiz & 65535, width = horiz >> 16;
    unsigned first = vert >> 16, height = vert & 65535;
    bool second = b[0x400/4] || b[0x40c/4];
    if ((second && (size != b[0x48/4] || vert != b[0x400/4] || horiz != b[0x40c/4])) ||
        (size >> 16) != cfg[0] || (size & 65535) != cfg[1] ||
        width <= 4 || height <= 4 || width - 4 != cfg[4] || height - 4 != cfg[5] ||
        left + width > cfg[0] || first + height > cfg[1] || ((left | first) & 1)) {
        return false;
    }
    *x = left + 2;
    *y = first + 2;
    return true;
}

#endif
