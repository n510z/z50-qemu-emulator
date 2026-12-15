# SPDX-License-Identifier: GPL-2.0-or-later
"""Encode changing, padded NV12 descriptors through the actual WI ring."""
from pathlib import Path
import json
import os
import shlex
import shutil
import subprocess
import tempfile
import unittest

from host_gcc import gcc_command
from test_s169_upgrades import MODELS, S169_H264_HARNESS

BASE = S169_H264_HARNESS.split('int main(')[0]
BASE = BASE.replace('int dummy;', 'unsigned sensor_window_y0, sensor_window_rows, '
                    'sensor_active_width, raw_win_xy, raw_win_wh, isp_resizer_regs[128]; '
                    'int imp_model; struct { uint32_t regs[260]; } imp[2];')
BASE = BASE.replace('static void cpu_physical_memory_read(hwaddr addr, void *buf, size_t len) {', r"""
#define Z50_ISP_RESIZER_WORDS 128
static uint32_t isp_row[8] = {4000,2268,6,8,3976,2236,3976,2236};
static uint32_t test_pyr[4] = {0x11369084, 0x11369084, 567u<<16|1000, 284u<<16|500};
static uint8_t wi_state=4;
static uint32_t wi_ring[2]={1,29};
static void cpu_physical_memory_read(hwaddr addr, void *buf, size_t len) {
    if (addr==0xc180a7c4 && len==1) { memcpy(buf,&wi_state,1); return; }
    if (addr==0xc1d774bc && len==8) { memcpy(buf,wi_ring,8); return; }
    if (len == 4) {
        const uint32_t offsets[4] = {0x10125c4c, 0x10126068, test_pyr[0]+0x64, test_pyr[0]+0xdc};
        for (unsigned i=0; i<4; i++) {
            if (addr == offsets[i]) { memcpy(buf, test_pyr+i, 4); return; }
        }
    }
    if (addr == 0xc18fa850 && len == sizeof isp_row) { memcpy(buf,isp_row,len); return; }
""")
BASE = BASE.replace('} Z50LabState;', r"""
    struct Z50IipVideo *iip_video;
    char *frame_video;
    unsigned frame_video_frames, frame_video_w, frame_video_h, frame_video_stride;
    unsigned engine_regs[9], ppc_frame_seq, image_command_config[2][25];
} Z50LabState;
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define error_report(...) fprintf(stderr,__VA_ARGS__)
static uint32_t ldl_le_p(const void *p) { uint32_t n; memcpy(&n,p,4); return GUINT32_FROM_LE(n); }
#include "nikon-z50-iip-video.h"
""")
HARNESS = BASE + r"""
static void test_deferred_input(void) {
    Z50IipVideo iip = {0};
    Z50H264State h = { .continuous=true, .encode=true, .frame_ns=25000000,
                       .frames=31, .in_addr={[4]=RAM_BASE, [5]=RAM_BASE+4096} };
    Z50LabState s = { .iip_video=&iip, .h264=&h };
    assert(!z50_h264_defer_iip(&s)); /* default off */
    h.wait_iip=true;
    z50_h264_sync_tick(&s);
    assert(deadline==1001000000LL && h.iip_deadline==1050000000LL);
    assert(!h.status && h.frames==31 && !iip.misses && !iip.copied && !h.encoder_failed);
    h.iip_deadline=1000000000LL;
    assert(!z50_h264_defer_iip(&s) && !h.iip_deadline);
    assert(!z50_iip_check_input(&s,RAM_BASE,RAM_BASE+4096,64,64,64));
    assert(iip.misses==1 && !iip.copied);
    assert(z50_h264_defer_iip(&s));
    iip.pending[0]=(Z50IipPicture){.y=RAM_BASE,.uv=RAM_BASE+4096,.width=64,.height=64,.pitch=64};
    iip.next=1;
    assert(!z50_h264_defer_iip(&s) && !h.iip_deadline && !iip.pending[0].reads);
    iip.pending[1]=iip.pending[0];
    iip.pending[1].uv+=128;
    iip.next++;
    assert(!z50_h264_defer_iip(&s));
    assert(!z50_iip_check_input(&s,RAM_BASE,RAM_BASE+4096,64,64,64));
    assert(iip.misses==2 && !iip.copied);
    iip.serial[1]=9;
    iip.epoch_guard=true;
    z50_iip_new_capture(&iip,10);
    assert(iip.next==2); /* still draining */
    iip.after_avc_stop=true;
    iip.epoch_guard=false;
    z50_iip_new_capture(&iip,10);
    assert(iip.next==2); /* opt-in only */
    iip.epoch_guard=true;
    z50_iip_new_capture(&iip,11);
    assert(!iip.next && iip.serial[1]==9 && !z50_iip_latest(&iip,RAM_BASE));
    assert(z50_h264_defer_iip(&s));
    h.in_addr[5]+=128;
    z50_h264_sync_tick(&s);
    assert(h.encoder_failed && !h.status && !h.iip_deadline && h.frames==31);
    h=(Z50H264State){.continuous=true,.encode=true,.wi_pace_bank=true,
                     .frame_ns=25000000,.frames=5};
    assert(z50_h264_pace_bank(&s) && h.wi_bank_deadline==1100000000LL);
    wi_ring[0]=2;
    assert(!z50_h264_pace_bank(&s) && !h.wi_bank_deadline);
    wi_ring[0]=1;
    assert(z50_h264_pace_bank(&s));
    h.wi_bank_deadline=1000000000LL;
    assert(!z50_h264_pace_bank(&s) && !h.encoder_failed);
    assert(z50_h264_pace_bank(&s));
    h.drain_group=true;
    assert(!z50_h264_pace_bank(&s) && !h.wi_bank_deadline);
    h.drain_group=false;
    wi_state=5;
    assert(!z50_h264_pace_bank(&s));
    wi_state=4;
    wi_ring[0]=30;
    assert(z50_h264_pace_bank(&s) && h.encoder_failed);
    deadline=0;
}
static void test_second_bank(unsigned lines) {
    uint32_t donor[8]={4200,2816,3,8,4188,2792,4188,2792};
    memcpy(isp_row,donor,sizeof donor);
    for (unsigned trial=0;trial<11;trial++) {
        Z50IipVideo v={.recording=true,.uhd_written=true,.after_avc_stop=true,.epoch_guard=true};
        Z50LabState s={.iip_video=&v,.ppc_frame_seq=448};
        s.v6.sensor_window_y0=26; s.v6.sensor_window_rows=3780;
        uint32_t *t=s.v6.isp_resizer_regs;
        t[0x170/4]=4200u<<16|5600; t[0x174/4]=0x90810; t[0x178/4]=3780u<<16;
        t[0x1d4/4]=2816; t[0x1e8/4]=4; t[0x1ec/4]=6;
        s.v6.imp_model=1; s.engine_regs[4]=0xf1; s.image_command_config[0][6]=2;
        uint32_t *w=v.window[1];
        unsigned height = trial==8 ? 2160 : lines;
        unsigned delta = (4320*(height+20)+255u)&~255u;
        w[0]=0x09000201; w[4]=w[5]=4320; w[8]=height<<16|4176; w[10]=delta;
        if (trial==6) w[5]-=16;
        if (trial==7) w[10]+=256;
        uint32_t bank[25]={[6]=2,[17]=RAM_BASE};
        if (trial==1) v.epoch_guard=false;
        z50_iip_video_submit(&s,3,1,RAM_BASE);
        assert(!v.next);
        if (trial==9 || trial==10) {
            /* S225: row 2 at tick 295, WI writes the preview right
             * after the deferred video slot, before the CH0 scan. */
            s.image_command_config[0][6] |= 8;
            z50_iip_video_submit(&s,3,3,0xf21a6c00);
            assert(v.deferred_y[3]==RAM_BASE);
            if (trial==10) {
                z50_iip_video_submit(&s,3,1,RAM_BASE+1024);
                assert(v.deferred_y[3]==RAM_BASE+1024);
            }
        }
        s.v6.imp[0].regs[0x48/4]=4200u<<16|2816;
        s.v6.imp[0].regs[0x400/4]=4u<<16|2796;
        s.v6.imp[0].regs[0x40c/4]=4192u<<16|4;
        s.v6.imp[1]=s.v6.imp[0];
        s.ppc_frame_seq=trial==2?456:451;
        if (trial==3) bank[17]+=1024;
        if (trial==4) s.v6.imp[1].regs[0x400/4]++;
        if (trial==5) z50_iip_new_capture(&v,450);
        z50_iip_video_row(&s,0,3,bank);
        assert(v.next==(trial==0 || trial==9));
        if (!trial || trial==9) {
            assert(v.pending[0].y==RAM_BASE+128 && v.pending[0].uv==RAM_BASE+128+delta);
            assert(v.pending[0].height==lines && v.pending[0].pitch==4320);
            assert(v.pending[0].submitted && v.pending[0].seq==451);
        }
        bank[17]=RAM_BASE;
        z50_iip_video_row(&s,0,3,bank);
        assert(v.next==(trial==0 || trial==9));
    }
}
static void test_second_bank_all_four_rows(unsigned lines) {
    /* S226: reproduce S225 slot 1 -> neighbor slot 3 -> IMP ready -> CH0 scan
     * across ALL four rows (0..3) of the first bank, verifying DEFER/RESCAN,
     * strict source order (0,1,2,3), and negative controls. */
    uint32_t donor[8]={4200,2816,3,8,4188,2792,4188,2792};
    memcpy(isp_row,donor,sizeof donor);
    unsigned delta = (4320*(lines+20)+255u)&~255u;
    Z50IipVideo v={.recording=true,.uhd_written=true,.after_avc_stop=true,.epoch_guard=true};
    Z50LabState s={.iip_video=&v,.ppc_frame_seq=500};
    s.v6.sensor_window_y0=26; s.v6.sensor_window_rows=3780;
    uint32_t *t=s.v6.isp_resizer_regs;
    t[0x170/4]=4200u<<16|5600; t[0x174/4]=0x90810; t[0x178/4]=3780u<<16;
    t[0x1d4/4]=2816; t[0x1e8/4]=4; t[0x1ec/4]=6;
    s.v6.imp_model=1; s.engine_regs[4]=0xf1; s.image_command_config[0][6]=10; /* slots 1 & 3 */
    uint32_t *w=v.window[1];
    w[0]=0x09000201; w[4]=w[5]=4320; w[8]=lines<<16|4176; w[10]=delta;
    /* Phase 1: submit slot 1 then neighbor slot 3 on all 4 rows BEFORE IMP is ready. */
    for (unsigned row=0; row<4; ++row) {
        uint32_t y_slot = RAM_BASE + row * 0x10000u;
        z50_iip_video_submit(&s, row, 1, y_slot);
        assert(v.next == 0 && v.deferred_y[row] == y_slot);
        z50_iip_video_submit(&s, row, 3, 0xf21a6c00u + row * 0x1000u);
        assert(v.next == 0 && v.deferred_y[row] == y_slot);
    }
    /* Phase 2: IMP becomes ready; CH0 scans all 4 rows in order -> 4x RESCAN, serial 0..3. */
    s.v6.imp[0].regs[0x48/4]=4200u<<16|2816;
    s.v6.imp[0].regs[0x400/4]=4u<<16|2796;
    s.v6.imp[0].regs[0x40c/4]=4192u<<16|4;
    s.v6.imp[1]=s.v6.imp[0];
    s.ppc_frame_seq=503;
    for (unsigned row=0; row<4; ++row) {
        uint32_t y_slot = RAM_BASE + row * 0x10000u;
        uint32_t bank[25] = { [6]=2, [17]=y_slot };
        z50_iip_video_row(&s, 0, row, bank);
        assert(v.next == row + 1 && v.deferred_y[row] == 0);
        assert(v.pending[row].y == y_slot + 128 && v.pending[row].uv == y_slot + 128 + delta);
        assert(v.pending[row].source == row && v.pending[row].submitted && v.pending[row].seq == 503);
        /* Second CH0 scan of the same row must NOT re-queue. */
        z50_iip_video_row(&s, 0, row, bank);
        assert(v.next == row + 1);
    }
    /* Phase 3: Negative controls across rows (0=wrong addr, 1=late >=8, 2=new capture). */
    for (unsigned neg=0; neg<3; ++neg) {
        Z50IipVideo vn={.recording=true,.uhd_written=true,.after_avc_stop=true,.epoch_guard=true};
        Z50LabState sn=s;
        sn.iip_video=&vn; sn.ppc_frame_seq=600;
        memset(sn.v6.imp, 0, sizeof sn.v6.imp);
        uint32_t *wn=vn.window[1];
        wn[0]=0x09000201; wn[4]=wn[5]=4320; wn[8]=lines<<16|4176; wn[10]=delta;
        for (unsigned row=0; row<4; ++row) {
            uint32_t y_slot = RAM_BASE + row * 0x10000u;
            z50_iip_video_submit(&sn, row, 1, y_slot);
            z50_iip_video_submit(&sn, row, 3, 0xf21a6c00u + row * 0x1000u);
        }
        sn.v6.imp[0]=s.v6.imp[0]; sn.v6.imp[1]=s.v6.imp[1];
        sn.ppc_frame_seq = (neg == 1) ? 608 : 603;
        if (neg == 2) { z50_iip_new_capture(&vn, 602); }
        for (unsigned row=0; row<4; ++row) {
            uint32_t y_slot = RAM_BASE + row * 0x10000u + (neg == 0 ? 1024u : 0u);
            uint32_t bank[25] = { [6]=2, [17]=y_slot };
            z50_iip_video_row(&sn, 0, row, bank);
        }
        assert(vn.next == 0);
    }
}

int main(int argc, char **argv) {
    if (argc==2 && !strcmp(argv[1],"wait")) {
        test_deferred_input();
        test_second_bank(2784);
        test_second_bank(2176);
        test_second_bank(1984);
        test_second_bank_all_four_rows(2784);
        test_second_bank_all_four_rows(2176);
        test_second_bank_all_four_rows(1984);
        return 0;
    }
    Z50LabState s = { .priv = (void *)1 };
    z50_h264_init(&s);
    Z50H264State *h = s.h264;
    assert(h && h->use_x264);
    uint32_t w = atoi(argv[1]), height = atoi(argv[2]), n = atoi(argv[3]);
    uint32_t pitch = w + 32;
    uint32_t y = RAM_BASE, uv = y + pitch * height;
    bool edge_test = argc == 5 && !strcmp(argv[4], "--test-edges");
    bool wi_uhd = argc == 5 && !edge_test && h->uhd25 && w == 3840;
    if (wi_uhd || edge_test) {
        pitch = w + 144;
        y += 128;
        uv = y + ((pitch * (height + 20) + 255) & ~255u);
    }
    uint32_t b = RAM_BASE + 0x1000000, r = RAM_BASE + 0x1f00000;
    assert(uv + pitch * height / 2 < b);
    if (edge_test) {
        memset(guest_ram, 0xff, b - RAM_BASE);
        fprintf(stderr, "EDGE_LAYOUT pitch=%u offset=%u delta=%u\n",
                pitch, y-RAM_BASE, uv-y);
    } else if (argc == 5) {
        /* Controlled window geometry. No WI mode acceptance is implied. */
        size_t size = 32 + 1400*932*2;
        s.frame_video = g_malloc(size);
        FILE *scene = fopen(argv[4], "rb");
        assert(scene && fread(s.frame_video, 1, size, scene) == size);
        fclose(scene);
        s.frame_video_frames = 1; s.frame_video_w = 1400;
        s.frame_video_h = 932; s.frame_video_stride = 2800;
        s.v6.sensor_window_y0 = height == 1080 ? 308 : 32;
        s.v6.sensor_window_rows = height == 1080 ? 1058 : 3728;
        if (h->uhd25 && w == 3840) {
            bool tall = height == 2560;
            s.v6.sensor_window_y0 = tall ? 26 : 308;
            s.v6.sensor_window_rows = tall ? 3780 : 3174;
            isp_row[1] = tall ? 2688 : 2268;
            isp_row[5] = isp_row[7] = tall ? 2640 : 2236;
            if (tall) {
                s.v6.imp_model=1;
                s.v6.imp[0].regs[0x48/4]=0xfa00a80;
                s.v6.imp[0].regs[0x400/4]=0xe0a54;
                s.v6.imp[0].regs[0x40c/4]=0xf8c000a;
                s.v6.imp[1]=s.v6.imp[0];
            }
            s.v6.isp_resizer_regs[0x170/4] = 4000u << 16 | 5600;
            s.v6.isp_resizer_regs[0x174/4] = 0xa080e;
            s.v6.isp_resizer_regs[0x178/4] = s.v6.sensor_window_rows << 16;
            s.v6.isp_resizer_regs[0x1d4/4] = isp_row[1];
            s.v6.isp_resizer_regs[0x1e8/4] = 7;
            s.v6.isp_resizer_regs[0x1ec/4] = 10;
        }
        s.engine_regs[4] = 0xf1;
        s.image_command_config[wi_uhd ? 0 : 1][6] = 1u << (wi_uhd ? 1 : 3);
        z50_iip_video_init(&s);
        assert(s.iip_video);
        uint32_t *window = s.iip_video->window[wi_uhd ? 1 : 3];
        window[0] = 0x09000201; window[4] = window[5] = pitch;
        window[8] = (height << 16) | w; window[10] = uv - y;
        if (wi_uhd) {
            unsigned first;
            assert(z50_iip_noise_start(&first) && first == 2188);
            test_pyr[0] = 0xd038e800;
            assert(!z50_iip_noise_start(&first));
            test_pyr[1] = test_pyr[0];
            test_pyr[2] = 660u<<16|1000;
            assert(!z50_iip_noise_start(&first));
            test_pyr[3] = 330u<<16|500;
            assert(z50_iip_noise_start(&first) && first == 2548);
            if (height == 2560 && !s.iip_video->pyramid_noise) {
                Z50IipPicture test = {.width=3840, .height=2560, .noise_start=first};
                uint8_t *plane = g_malloc(w*height);
                memset(plane, 45, w*height);
                z50_iip_noise(&test, plane, false);
                unsigned hot=0, cold=0;
                for (unsigned k=0; k<w*12; ++k) {
                    hot += plane[first*w+k]>90;
                    cold += plane[k]>90;
                }
                assert(hot > 3*cold && cold > 0);
                assert(z50_iip_luma_delta(29) == -5);
                assert(z50_iip_luma_delta(167) == 40);
                memset(plane, 167, w*height);
                z50_iip_noise(&test, plane, true);
                assert(plane[2400*w] < 185 && plane[2559*w] > 190);
                g_free(plane);
            }
            window[10] -= 256;
            z50_iip_video_submit(&s, 0, 1, RAM_BASE);
            assert(!s.iip_video->next);
            window[10] += 256;
            z50_iip_video_submit(&s, 0, 1, RAM_BASE + 128);
            assert(!s.iip_video->next);
            uint32_t bank[25] = { [6] = 2, [17] = RAM_BASE };
            for (unsigned row = 0; row < 4; ++row) {
                z50_iip_video_row(&s, 0, row, bank);
                z50_iip_video_row(&s, 0, row, bank);
                assert(s.iip_video->next == row+1);
                assert(!s.iip_video->pending[row].submitted &&
                       s.iip_video->pending[row].source == row);
            }
            z50_iip_video_submit(&s, 4, 1, RAM_BASE);
            assert(s.iip_video->pending[4].submitted && s.iip_video->pending[4].source == 4);
            s.engine_regs[4] = 0;
            z50_iip_video_mode(&s);
            s.engine_regs[4] = 0xf1;
            z50_iip_video_mode(&s);
            assert(!s.iip_video->uhd_written && !s.iip_video->serial[1]);
            if (getenv("TEST_PYR_567")) {
                test_pyr[0] = test_pyr[1] = 0x11369084;
                test_pyr[2] = 567u<<16|1000;
                test_pyr[3] = 284u<<16|500;
            }
        }
    }
    reg_w(&s, 0xe00, 0x8000 | w);
    reg_w(&s, 0xe04, height);
    reg_w(&s, 0xe10, 6);
    reg_w(&s, 0x480, 0x40000000 | pitch);
    reg_w(&s, 0x490, b);
    reg_w(&s, 0x494, 32); /* force first access unit across two banks */
    reg_w(&s, 0x498, b + 32);
    reg_w(&s, 0x49c, 0xe00000);
    reg_w(&s, 0x4b0, r);
    reg_w(&s, 0x4c4, 64);
    reg_w(&s, 0x440, 3);
    reg_w(&s, 0xc00, 0x8000);
    FILE *out = fopen("movie.h264", "wb");
    assert(out);
    unsigned off = 0;
    for (unsigned f = 0; f < n; f++) {
        uint32_t i = 32 * ((f / 3) & 1) + 4 * (f % 3);
        reg_w(&s, 0x438, i); reg_w(&s, 0x43c, y);
        reg_w(&s, 0x438, i + 1); reg_w(&s, 0x43c, uv);
        for (unsigned j = 0; j < height; j++) {
            uint8_t *p = guest_ram + y - RAM_BASE + j * pitch;
            memset(p, 32 + 16 * (f % 12), w);
            if (edge_test) {
                if (j < 16 || j >= height-16) {
                    memset(p, j < 16 ? 192 : 64, w);
                }
                memset(p, 96, 16);
                memset(p+w-16, 224, 16);
            }
        }
        for (unsigned j = 0; j < height / 2; j++) {
            uint8_t *p = guest_ram + uv - RAM_BASE + j * pitch;
            for (unsigned k = 0; k < w; k += 2) {
                bool edge = edge_test && (j < 8 || j >= height/2-8 || k < 16 || k >= w-16);
                p[k] = edge ? 168 : 88;
                p[k + 1] = edge ? 80 : 167;
            }
        }
        if (s.iip_video) {
            z50_iip_video_submit(&s, f%8, wi_uhd ? 1 : 3, RAM_BASE);
            if (wi_uhd) {
                assert(s.iip_video->next == f+1);
                assert(s.iip_video->pending[f].y == y && s.iip_video->pending[f].uv == uv);
            }
        }
        saved_cb(saved_opaque);
        assert(!h->encoder_failed && h->frames == f + 1);
        unsigned count = reg_r(&s, 0xea4);
        assert(count == (f % 6 ? 2 : 4));
        for (unsigned j = 0; j < count; j++) {
            uint8_t *rec = guest_ram + (r - RAM_BASE) + off;
            uint32_t addr, len;
            memcpy(&addr, rec, 4); memcpy(&len, rec + 4, 4);
            len &= 0x7ffffff;
            assert(z50_copy_ram_range(addr, len));
            uint8_t *p = guest_ram + (addr - RAM_BASE);
            assert(len > 4 && (p[4] & 31) == rec[7] >> 3);
            assert(fwrite(p, 1, len, out) == len);
            off = (off + 8) % 64;
        }
        reg_w(&s, 0xc30, h->status);
    }
    fclose(out);
    reg_w(&s, 0xc00, 0x2000);
    saved_cb(saved_opaque);
    assert(!h->encoder && (h->status & 0x8000));
    if (s.iip_video) {
        assert(s.iip_video->copied == n);
        g_free(s.frame_video); g_free(s.iip_video); g_free(h);
        return 0;
    }
    reg_w(&s, 0xc30, h->status);
    reg_w(&s, 0x440, 3);
    reg_w(&s, 0xc00, 0x8000);
    saved_cb(saved_opaque); /* no input: must never report a completed picture */
    assert(h->encoder_failed && !h->frames && !h->encoder && !(h->status & 0x1000));
    g_free(h);
    return 0;
}
"""


class EncoderTests(unittest.TestCase):
    def test_moving_nv12_1080_and_open_gate(self):
        env = dict(os.environ, Z50_H264_MODEL='1', Z50_H264_STREAM='1', Z50_H264_ENCODE='1',
                   Z50_H264_X264='1', Z50_H264_FLOW='0', Z50_H264_ALL_INTRA='0',
                   Z50_UHD25='0', Z50_H264_FPS='10', Z50_PYRAMID_NOISE='0')
        ffmpeg = os.getenv('TEST_FFMPEG') or shutil.which('ffmpeg')
        if not ffmpeg:
            self.skipTest('FFmpeg needed for output verification')
        if os.name == 'nt':
            prefix = Path('C:/msys64/mingw64')
            env['PATH'] = str(prefix/'bin') + os.pathsep + env['PATH']
            lib = prefix/'lib/libx264.a'
            if not lib.is_file():
                self.skipTest('optional MSYS2 mingw-w64-x86_64-libx264 missing')
            flags = ['-I'+str(prefix/'include/glib-2.0'), '-I'+str(prefix/'lib/glib-2.0/include'),
                     '-L'+str(prefix/'lib'), '-lglib-2.0', str(lib), '-lwinpthread']
        else:
            if subprocess.call(['pkg-config', '--exists', 'x264']):
                self.skipTest('optional x264 missing')
            flags = shlex.split(subprocess.check_output(
                ['pkg-config', '--libs', '--cflags', 'glib-2.0', 'x264'], text=True))
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            exe = root / ('encoder.exe' if os.name == 'nt' else 'encoder')
            (root/'encoder.c').write_text(HARNESS)
            subprocess.run([*gcc_command(), '-std=gnu11', '-O2', '-DZ50_HAVE_X264', '-I',
                            str(MODELS), 'encoder.c', *flags, '-lm', '-o', exe.name],
                           cwd=root, env=env, check=True, timeout=60)
            wait = subprocess.run([str(exe), 'wait'], cwd=root, env=env,
                                  stderr=subprocess.PIPE, timeout=10)
            self.assertEqual(wait.returncode, 0, wait.stderr.decode(errors='replace'))
            for event in (b'Z50_AVC_IIP_READY', b'Z50_AVC_IIP_TIMEOUT', b'input_changed_during_wait=1'):
                self.assertEqual(wait.stderr.count(event), 1)
            # 3 heights x (9 trials with DEFER + 4 positive rows + 3x4 negative rows) = 3 x 25 = 75 DEFER;
            # 3 heights x (2 positive trials + 4 positive rows) = 3 x 6 = 18 RESCAN.
            self.assertGreaterEqual(wait.stderr.count(b'Z50_IIP_DEFER '), 3 * 16)
            self.assertEqual(wait.stderr.count(b'Z50_IIP_RESCAN '), 3 * 6)
            for w, h, n in [(1920, 1080, 12), (3248, 2160, 3), (3840, 2560, 3), (128, 96, 600)]:
                with self.subTest(size=(w, h)):
                    subprocess.run([str(exe), str(w), str(h), str(n)], cwd=root, env=env,
                                   check=True, timeout=60, stderr=subprocess.PIPE)
                    decoded = subprocess.check_output([
                        ffmpeg, '-v', 'error', '-xerror', '-i', 'movie.h264',
                        '-pix_fmt', 'yuv420p', '-f', 'rawvideo', '-'], cwd=root, timeout=60)
                    pixels = w*h
                    frame = pixels*3//2
                    self.assertEqual(len(decoded), n*frame)
                    for i in range(n):
                        start = i*frame
                        for pos in (0, pixels//2, pixels-1):
                            self.assertAlmostEqual(decoded[start+pos], 32+16*(i % 12), delta=3)
                        self.assertAlmostEqual(decoded[start+pixels], 88, delta=3)
                        self.assertAlmostEqual(decoded[start+pixels*5//4], 167, delta=3)
            self.check_og1(root, exe, env, ffmpeg)
            self.check_pyramid(root, exe, env, ffmpeg)
            self.check_rates(root, exe, env, ffmpeg)

    def check_pyramid(self, root, exe, env, ffmpeg):
        import struct
        from PIL import Image
        from video_source import _rgb_to_rggb12
        scene = Image.new('RGB', (1400, 932), (175, 175, 175))
        scene.paste((15, 15, 15), (0, 0, 700, 932))
        header = struct.pack('<4s7I', b'Z50V', 1400, 932, 2800, 1, 25, 1, 1)
        (root/'tones.z50vid').write_bytes(header + _rgb_to_rggb12(scene.tobytes(), *scene.size))
        opts = dict(env, Z50_IIP_VIDEO_DMA='1', Z50_IIP_GRID='0', Z50_UHD25='1',
                    Z50_PYRAMID_NOISE='1', Z50_PYRAMID_LUMA='1', TEST_PYR_567='1')
        measurements = {}
        for q, first in ((567, 2188), (660, 2548)):
            if q == 660:
                opts.pop('TEST_PYR_567')
            run = subprocess.run([str(exe), '3840', '2560', '3', 'tones.z50vid'], cwd=root,
                                 env=opts, check=True, timeout=60, stderr=subprocess.PIPE)
            self.assertEqual(run.stderr.count(f'first={first} rows='.encode()), 3)
            self.assertEqual(run.stderr.count(b'Z50_IIP_LUMA order='), 3)
            raw = subprocess.check_output([ffmpeg, '-v', 'error', '-xerror', '-i', 'movie.h264',
                                           '-pix_fmt', 'gray', '-f', 'rawvideo', '-'], cwd=root, timeout=60)
            self.assertEqual(len(raw), 3*3840*2560)
            def means(row):
                start = row*3840
                return [round(sum(raw[start+x:start+x+1700])/1700, 2) for x in (100, 2020)]
            measurements[q] = [means(j) for j in (2000, 2300, 2559)]
            if os.getenv('Z50_PYR_RESULTS'):
                dest = Path(os.environ['Z50_PYR_RESULTS'])
                shutil.copyfile(root/'movie.h264', dest/f'tones-{q}.h264')
                Image.frombytes('L', (3840, 2560), raw[:3840*2560]).resize((480, 320)).save(dest/f'tones-{q}.png')
        if os.getenv('Z50_PYR_RESULTS'):
            (dest/'tones.json').write_text(json.dumps(measurements, indent=2))
        self.assertLess(measurements[567][1][0], measurements[660][1][0]-2)
        self.assertGreater(measurements[567][1][1], measurements[660][1][1]+35)
        for i in (0, 2):
            for side in range(2):
                self.assertAlmostEqual(measurements[567][i][side], measurements[660][i][side], delta=2)

    def check_rates(self, root, exe, env, ffmpeg):
        # Check timing from the elementary stream, independent of MOV tables
        # and of the 10 fps QEMU clock used during this test.
        for w, h, uhd25, rate in [(3840, 2160, '1', '25/1'), (3840, 2560, '1', '25/1'),
                                  (4096, 2032, '1', '25/1'), (4160, 2000, '1', '25/1'),
                                  (4176, 2176, '1', '25/1'), (4176, 1984, '1', '25/1'), (4176, 1984, '0', '30000/1001'),
                                  (3840, 2160, '0', '30000/1001'), (1920, 1080, '1', '60000/1001')]:
            with self.subTest(size=(w, h), uhd25=uhd25, rate=rate):
                subprocess.run([str(exe), str(w), str(h), '3'], cwd=root,
                               env=dict(env, Z50_UHD25=uhd25), check=True, timeout=60,
                               stderr=subprocess.PIPE)
                info = subprocess.run([ffmpeg, '-hide_banner', '-xerror', '-i', 'movie.h264',
                                       '-vf', 'showinfo', '-frames:v', '1', '-f', 'null', '-'],
                                      cwd=root, timeout=60, check=True, text=True, stderr=subprocess.PIPE)
                self.assertIn('frame_rate: ' + rate, info.stderr)

    def check_og1(self, root, exe, env, ffmpeg):
        from PIL import Image
        from og_coverage import chart, measure
        from video_source import _rgb_to_rggb12
        import struct
        scene = chart().convert('RGB')
        header = struct.pack('<4s7I', b'Z50V', 1400, 932, 2800, 1, 30000, 1001, 1)
        (root/'og.z50vid').write_bytes(header + _rgb_to_rggb12(scene.tobytes(), *scene.size))
        opts = dict(env, Z50_IIP_VIDEO_DMA='1', Z50_IIP_GRID='0')
        report = {}
        for w, h, span, profile in ((1920, 1080, 3174, ''), (3248, 2160, 3728, ''),
                                    (3840, 2560, 3728, ''), (3840, 2160, 3131, 'control'),
                                    (3840, 2560, 3696, 'c2')):
            with self.subTest(og1=(w, h, profile)):
                opts['Z50_UHD25'] = '1' if profile else '0'
                subprocess.run([str(exe), str(w), str(h), '3', 'og.z50vid'], cwd=root,
                               env=opts, check=True, timeout=60)
                data = subprocess.check_output([
                    ffmpeg, '-v', 'error', '-xerror', '-i', 'movie.h264',
                    '-pix_fmt', 'gray', '-f', 'rawvideo', '-'], cwd=root, timeout=60)
                self.assertEqual(len(data), w*h*3)
                result = measure(Image.frombytes('L', (w, h), data[:w*h]))
                self.assertEqual(result['uncropped_consistent'], span == 3728)
                self.assertAlmostEqual(result['x']['visible_percent'],
                                       99.4 if profile else 100, delta=.15)
                self.assertAlmostEqual(result['y']['visible_percent'],
                                       span/3728*100, delta=.15)
                report[profile or f'{w}x{h}'] = result
        if os.getenv('Z50_OG1_RESULTS'):
            Path(os.environ['Z50_OG1_RESULTS']).write_text(json.dumps(dict(
                scope='Isolated IIP to x264, injected mode descriptors, three frames each. No WI boot or MOV.',
                measurements=report), indent=2) + '\n', encoding='utf8')
