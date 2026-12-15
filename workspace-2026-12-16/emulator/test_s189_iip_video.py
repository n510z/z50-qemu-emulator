# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise movie IIP row selection, Bayer crop, colour conversion and NV12 DMA."""
from pathlib import Path
import os
import shlex
import subprocess
import tempfile
import unittest

from host_gcc import gcc_command
from overlay_fixture import generate_overlay


HARNESS = r"""
#include <assert.h>
#include <math.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <glib.h>
#undef assert
#define assert(x) do { if (!(x)) { fprintf(stderr, "Failed line %d: %s\n", __LINE__, #x); exit(1); } } while(0)
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define error_report(...) fprintf(stderr,__VA_ARGS__)
static uint32_t ldl_le_p(const void *p) { uint32_t n; memcpy(&n,p,4); return GUINT32_FROM_LE(n); }
static uint16_t lduw_le_p(const void *p) { uint16_t n; memcpy(&n,p,2); return GUINT16_FROM_LE(n); }
typedef struct {
    struct Z50IipVideo *iip_video;
    char *frame_video;
    unsigned frame_video_frames, frame_video_w, frame_video_h, frame_video_stride;
    unsigned engine_regs[9], ppc_frame_seq, image_command_config[2][25];
#define Z50_ISP_RESIZER_WORDS 128
    struct { unsigned sensor_window_y0, sensor_window_rows, raw_win_xy, raw_win_wh, sensor_active_width;
             uint32_t isp_resizer_regs[Z50_ISP_RESIZER_WORDS];
             bool imp_model; struct { uint32_t regs[260]; } imp[2]; } v6;
} Z50LabState;
#define BASE 0x8b8ac800u
#define UV (BASE + 1024u)
static uint8_t ram[0x339800];
static uint32_t ram_limit = 2048;
static unsigned writes;
static bool z50_copy_ram_range(uint32_t addr, uint64_t n) {
    return addr>=BASE && (uint64_t)addr+n <= BASE+ram_limit;
}
static void cpu_physical_memory_write(uint32_t addr, const void *buf, size_t n) {
    assert(z50_copy_ram_range(addr,n));
    memcpy(ram+(addr-BASE),buf,n);
    writes++;
}
static uint32_t row5[8]={4000,2688,6,8,3976,2640,3976,2640};
static void cpu_physical_memory_read(uint32_t addr, void *buf, size_t n) {
    if (addr==0xc18fa850 && n==sizeof(row5)) { memcpy(buf,row5,n); return; }
    assert(z50_copy_ram_range(addr,n));
    memcpy(buf,ram+(addr-BASE),n);
}
#include "nikon-z50-iip-video.h"
static void win(Z50LabState *s, unsigned off, unsigned v) {
    z50_iip_video_window(s,0x20100400+0x40*4+off,v);
}
static void px(uint8_t *p, unsigned val) {
    p[0]=val & 255;
    p[1]=val >> 8;
}
int main(void) {
    enum { W=12,H=32,S=W*2+4,P=16 };
    uint8_t scene[32+2*H*S]={0};
    Z50LabState s = {.frame_video=(char *)scene,.frame_video_frames=2,
                     .frame_video_w=W,.frame_video_h=H,.frame_video_stride=S};
    assert(z50_iip_check_input(&s,0,0,W,H,P));
    z50_iip_video_init(&s);
    assert(s.iip_video);
    uint32_t *t2=s.v6.isp_resizer_regs;
    Z50IipColumns x;
    t2[0x170/4]=4000u<<16|5600; t2[0x174/4]=0xa080e;
    unsigned top, count;
    s.v6.sensor_window_y0=26;
    s.v6.sensor_window_rows=3780;
    t2[0x178/4]=3780<<16; t2[0x1d4/4]=2688;
    t2[0x1e8/4]=7; t2[0x1ec/4]=10;
    assert(!z50_iip_readout(&s,3840,&top,&count,&x));
    s.v6.imp_model=true;
    s.v6.imp[0].regs[0x48/4]=0xfa00a80;
    s.v6.imp[0].regs[0x400/4]=0xe0a54;
    s.v6.imp[0].regs[0x40c/4]=0xf8c000a;
    assert(z50_iip_readout(&s,3840,&top,&count,&x) && top==16 && count==3696);
    assert(x.left==12 && x.span==3976 && x.full==4000);
    s.v6.imp[1].regs[0x40c/4]=0xf8c000a;
    assert(!z50_iip_readout(&s,3840,&top,&count,&x));
    s.v6.imp[1]=s.v6.imp[0];
    row5[3]=4; row5[5]=row5[7]=2652;
    s.v6.imp[0].regs[0x400/4]=s.v6.imp[1].regs[0x400/4]=0xe0a60;
    assert(z50_iip_readout(&s,3840,&top,&count,&x) && top==16 && count==3713);
    /* S196: stock row cannot supply a tall frame on its own. Preserve
     * the last validated movie geometry only while T2 and IMP agree. */
    s.engine_regs[4]=0x80;
    z50_iip_video_mode(&s);
    assert(z50_iip_readout(&s,3840,&top,&count,&x));
    row5[1]=2268; row5[3]=8; row5[5]=row5[7]=2236;
    assert(z50_iip_readout(&s,3840,&top,&count,&x) && count==3713);
    s.v6.imp[1].regs[0x400/4]=0xe0a54;
    assert(!z50_iip_readout(&s,3840,&top,&count,&x));
    s.v6.imp[1]=s.v6.imp[0];
    assert(!z50_iip_readout(&s,3840,&top,&count,&x));
    s.engine_regs[4]=0;
    z50_iip_video_mode(&s);
    row5[1]=2688;
    row5[3]=8; row5[5]=row5[7]=2640;
    s.v6.imp[0].regs[0x400/4]=s.v6.imp[1].regs[0x400/4]=0xe0a54;
    row5[2]=13;
    assert(!z50_iip_readout(&s,3840,&top,&count,&x));
    row5[2]=0; row5[4]=row5[6]=4000;
    /* An ISP claim of 4000 cannot override the narrower IMP rectangle. */
    assert(!z50_iip_readout(&s,3840,&top,&count,&x));
    row5[2]=6; row5[4]=row5[6]=3976;
    t2[0x170/4]=0;
    assert(!z50_iip_readout(&s,3840,&top,&count,&x));
    t2[0x170/4]=4000u<<16|5600;
    row5[1]=2268;
    assert(!z50_iip_readout(&s,3840,&top,&count,&x));
    row5[5]=row5[7]=2236;
    s.v6.sensor_window_y0=308;
    s.v6.sensor_window_rows=3174;
    t2[0x178/4]=3174<<16; t2[0x1d4/4]=2268;
    assert(z50_iip_readout(&s,3840,&top,&count,&x) && top==298 && count==3131);
    s.v6.sensor_window_y0=s.v6.sensor_window_rows=0;
    /* Chained IIP command list: src type/index, scale descriptor, output selector. */
    uint32_t cmds[] = {0x10030014,0x10000000,0x40,0x00020054,BASE+512};
    uint32_t desc[] = {12<<16,16<<16,0x10911,0,0,0x10902,2160<<16|3840,0};
    uint32_t controls[22];
    memcpy(ram,cmds,sizeof cmds); memcpy(ram+512,desc,sizeof desc);
    assert(z50_iip_unit_words(BASE,controls));
    assert(controls[5]==0x10000000 && controls[6]==0x40 && controls[21]==BASE+512);
    assert(!z50_iip_unit_words(BASE+1,controls));
    assert(!z50_iip_unit_words(BASE+2048,controls));
    assert(!z50_iip_unit_words(BASE+1024,controls));
    assert(!z50_iip_unit_words(0x20100800,controls));
    s.iip_video->lists[5]=BASE;
    uint32_t path[25]={[4]=1u<<5};
    z50_iip_probe(&s,path);
    assert(!writes);
    memset(ram,0xee,sizeof ram);
    for (unsigned j=0;j<H;j++) {
        for (unsigned i=0;i<W;i++) {
            uint8_t *p=scene+32+j*S+i*2;
            px(p, j<2 || j>=H-2 ? 4095 : 0);
            px(p+H*S, ((i|j)&1) ? 0 : 4095);
        }
    }
    uint32_t cfg[25]={[6]=1u<<4,[20]=BASE};
    win(&s,0,1); win(&s,16,P); win(&s,20,P); win(&s,32,H<<16|W); win(&s,40,1024);
    /* Interrupt mask, active row slot, relative UV, pitch and overlap all matter. */
    z50_iip_video_row(&s,0,1,cfg); assert(!s.iip_video->next);
    s.engine_regs[4]=0xf1;
    cfg[6]=0; z50_iip_video_row(&s,0,1,cfg); assert(!s.iip_video->next);
    cfg[6]=1u<<4;
    win(&s,40,16); z50_iip_video_row(&s,0,1,cfg); assert(!s.iip_video->next);
    win(&s,40,0xffffffffu); z50_iip_video_row(&s,0,1,cfg); assert(!s.iip_video->next);
    win(&s,40,1024); win(&s,20,8); z50_iip_video_row(&s,0,1,cfg); assert(!s.iip_video->next);
    win(&s,20,P);
    s.v6.sensor_window_y0=32; s.v6.sensor_window_rows=3728;
    z50_iip_video_row(&s,0,1,cfg);
    assert(s.iip_video->next==1);
    assert(!z50_iip_check_input(&s,BASE,UV+4,W,H,P));
    assert(!z50_iip_check_input(&s,BASE,UV,W,H+2,P));
    assert(!z50_iip_check_input(&s,BASE,UV,W,H,P+4));
    assert(!writes);
    /* The stored full-height frame survives a later mode switch. */
    s.v6.sensor_window_y0=308; s.v6.sensor_window_rows=1058;
    assert(z50_iip_check_input(&s,BASE,UV,W,H,P));
    assert(writes==H+H/2);
    assert(ram[0]==235 && ram[(H-1)*P]==235 && ram[H/2*P]==16);
    assert(ram[1024+8*P]==128 && ram[1025+8*P]==128);
    for (unsigned j=0;j<H;j++) for (unsigned i=W;i<P;i++) {
        assert(ram[j*P+i]==0xee);
        if (j<H/2) { assert(ram[1024+j*P+i]==0xee); }
    }
    /* 3x decimation in mode 15 covers only 3174 physical rows. */
    z50_iip_video_row(&s,0,2,cfg);
    assert(s.iip_video->pending[1].top==276 && s.iip_video->pending[1].rows==3174);
    assert(z50_iip_check_input(&s,BASE,UV,W,H,P));
    assert(ram[0]<150 && ram[(H-1)*P]<150 && ram[H/2*P]==16);
    s.v6.sensor_window_rows=3174; s.ppc_frame_seq=1;
    z50_iip_video_row(&s,0,3,cfg);
    assert(z50_iip_check_input(&s,BASE,UV,W,H,P));
    assert(ram[0]==63 && ram[1024]==102 && ram[1025]==240);
    /* Every output luma site is reconstructed, not 2x2 nearest-cell replication. */
    for (unsigned j=0;j<H;j++) for (unsigned i=0;i<W;i++) {
        px(scene+32+j*S+i*2,i*350);
    }
    s.ppc_frame_seq=2;
    z50_iip_video_row(&s,0,4,cfg);
    assert(z50_iip_check_input(&s,BASE,UV,W,H,P));
    for (unsigned i=1;i<W;i++) { assert(ram[i] > ram[i-1]); }
    s.image_command_config[1][6] = (1u << 4);
    z50_iip_video_submit(&s,2,4,BASE+128);
    assert(z50_iip_check_input(&s,BASE+128,UV+128,W,H,P));
    assert(!z50_iip_check_input(&s,BASE+256,UV+256,W,H,P));
    unsigned first = s.iip_video->next-1;
    assert(s.iip_video->pending[first].source==0);
    unsigned after = writes;
    s.ppc_frame_seq += 8;
    cfg[20] = BASE+128;
    z50_iip_video_row(&s,0,2,cfg);
    assert(s.iip_video->next==first+1);
    assert(z50_iip_check_input(&s,BASE+128,UV+128,W,H,P));
    assert(writes==after && s.iip_video->pending[first].reads==2);
    /* A new submit can reuse the same addresses and is a new source frame. */
    z50_iip_video_submit(&s,3,4,BASE+128);
    assert(z50_iip_check_input(&s,BASE+128,UV+128,W,H,P));
    assert(ram[128]==63 && ram[1152]==102 && ram[1153]==240);
    assert(!s.iip_video->pending[first+1].replaced_unread);
    z50_iip_video_submit(&s,4,4,BASE+128);
    z50_iip_video_submit(&s,5,4,BASE+128);
    assert(s.iip_video->pending[first+3].replaced_unread);
    /* Do not use an older descriptor when the newer UV plane changed. */
    win(&s,40,1152);
    z50_iip_video_submit(&s,6,4,BASE+128);
    assert(!z50_iip_check_input(&s,BASE+128,UV+128,W,H,P));
    assert(z50_iip_check_input(&s,BASE+128,UV+256,W,H,P));
    assert(s.iip_video->pending[first+4].source==4);
    /* Wrap the descriptor history. Ignore stale metadata from a previous REC. */
    for (unsigned i=0;i<1025;++i) { z50_iip_video_submit(&s,i%8,4,BASE); }
    assert(!z50_iip_check_input(&s,BASE+128,UV+256,W,H,P));
    assert(z50_iip_check_input(&s,BASE,UV+128,W,H,P));
    s.engine_regs[4]=0x71; z50_iip_video_mode(&s);
    assert(z50_iip_check_input(&s,BASE,UV+128,W,H,P));
    s.engine_regs[4]=0xf1; z50_iip_video_mode(&s);
    assert(!z50_iip_check_input(&s,BASE,UV+128,W,H,P));
    assert(!s.iip_video->serial[4]);
    /* Reproduce the WI ring order across the bank boundary. */
    ram_limit=sizeof ram;
    win(&s,40,1024);
    for (unsigned i=0;i<8;i++) {
        z50_iip_video_submit(&s,i,4,BASE+128*i);
    }
    unsigned order[6]={2,0,1,5,3,4};
    for (unsigned f=0;f<6;f++) {
        unsigned i=order[f];
        assert(z50_iip_check_input(&s,BASE+128*i,UV+128*i,W,H,P));
        assert(s.iip_video->pending[i].source==i);
        assert(ram[128*i]==(i%2 ? 63 : 24));
    }
    /* Exact movie window 3 from S189 WI 1080p. Full row-stride copy
     * must preserve the 12-row gap in front of the chroma plane. */
    s.image_command_config[1][6]=0x1f9;
    uint32_t *w=s.iip_video->window[3];
    w[0]=0x09000201; w[4]=w[5]=1920; w[8]=0x04380780; w[10]=0x1ffe00;
    s.v6.raw_win_xy=0x001c0038; s.v6.raw_win_wh=0x042215e0;
    s.v6.sensor_window_rows=1058;
    memset(ram,0xee,sizeof ram);
    z50_iip_video_submit(&s,0,3,BASE);
    assert(z50_iip_check_input(&s,BASE,BASE+0x1ffe00,1920,1080,1920));
    assert(ram[1920*1080-1]!=0xee && ram[1920*1080]==0xee);
    assert(ram[0x1ffdff]==0xee && ram[0x1ffe00]!=0xee);
    assert(ram[0x1ffe00+1920*540]==0xee);
    /* S189 WI class-9 list. Generate all 30x136 tiles between measured
     * outer corners, with a final coded row beyond the 1080 lines. */
    s.iip_video->grid=true; s.v6.sensor_active_width=1864;
    s.iip_video->lists[8]=BASE+0x300000;
    uint32_t job[34]={[0]=0x01220000,[21]=136u<<16|30,[22]=BASE+0x301000};
    memcpy(ram+0x300000,job,sizeof job);
    for (unsigned row=0;row<136;row++) for (unsigned col=0;col<30;col++) {
        unsigned x=971+(475698-971)*col/30, r=971+(475698-971)*(col+1)/30;
        unsigned y=880+(269896-880)*row/136, b=880+(269896-880)*(row+1)/136;
        uint32_t t[10]={x,y,r,y,x,b,r,b,0x306,0};
        memcpy(ram+0x301000+(row*30+col)*40,t,sizeof t);
    }
    z50_iip_video_submit(&s,1,3,BASE);
    assert(z50_iip_check_input(&s,BASE,BASE+0x1ffe00,1920,1080,1920));
    z50_iip_video_submit(&s,2,3,BASE);
    after=writes;
    /* A nonseparable last tile fails before DMA, including coded padding. */
    ram[0x301000+(30*136-1)*40+16]^=1;
    assert(!z50_iip_check_input(&s,BASE,BASE+0x1ffe00,1920,1080,1920));
    ram[0x301000+(30*136-1)*40+16]^=1;
    job[21]=1u<<16|1;
    memcpy(ram+0x300000,job,sizeof job);
    assert(!z50_iip_check_input(&s,BASE,BASE+0x1ffe00,1920,1080,1920));
    job[22]=0x20100800;
    memcpy(ram+0x300000,job,sizeof job);
    assert(!z50_iip_check_input(&s,BASE,BASE+0x1ffe00,1920,1080,1920));
    assert(writes==after);
    Z50IipAxis g[4];
    z50_iip_grid_axis(g,4,4,16,0,1,1,16,4*256,8*256);
    for (unsigned i=0;i<4;i++) {
        Z50IipAxis want=z50_iip_axis(i,4,16,4,4,16);
        assert(!memcmp(&want,g+i,sizeof want));
    }
    g_free(s.iip_video);
}
"""


class IipVideoTests(unittest.TestCase):
    def test_generated_board_and_pixels(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            board = generate_overlay(root)
            src = (board/'nikon-z50-display.c').read_text(encoding='utf8')
            self.assertLess(src.index('#include "nikon-z50-iip-video.h"'),
                            src.index('#include "nikon-z50-h264.h"'))
            self.assertIn('z50_iip_video_window(s, addr, value);', src)
            self.assertIn('z50_iip_video_init(s);', src)
            self.assertIn('s->iip_video->lists[(addr - 0x20100800) >> 5]', src)
            self.assertIn('z50_iip_video_row(s, ch, row, cfg);', src)
            (root/'iipvideo.c').write_text(HARNESS)
            env = dict(os.environ, Z50_IIP_VIDEO_DMA='1')
            if os.name == 'nt':
                prefix = Path('C:/msys64/mingw64')
                env['PATH'] = str(prefix/'bin') + os.pathsep + env['PATH']
                flags = ['-I'+str(prefix/'include/glib-2.0'), '-I'+str(prefix/'lib/glib-2.0/include'),
                         '-L'+str(prefix/'lib'), '-lglib-2.0']
            else:
                flags = shlex.split(subprocess.check_output(
                    ['pkg-config', '--libs', '--cflags', 'glib-2.0'], text=True))
            exe = root/('iipvideo.exe' if os.name == 'nt' else 'iipvideo')
            subprocess.run([*gcc_command(), '-std=c11', '-Wall', '-Wextra', '-Werror',
                            '-I'+str(board), 'iipvideo.c', *flags, '-lm', '-o', exe.name],
                           env=env, cwd=root, check=True, timeout=90)
            subprocess.run([str(exe)], cwd=root, env=env, check=True, timeout=30)


if __name__ == '__main__':
    unittest.main()
