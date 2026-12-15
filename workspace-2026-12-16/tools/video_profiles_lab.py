# SPDX-License-Identifier: GPL-3.0-or-later
"""Three-choice ARM prototype. Not wired into the camera's menu or flash map."""
import struct
import build_z50 as b
from keystone import Ks, KS_ARCH_ARM, KS_MODE_THUMB

BASE=0x20000000  # Test harness address, NOT verified free space in Z50.
COPY=BASE
LABEL=BASE+0x100
RATES=BASE+0x180
LABEL_POINTERS=BASE+0x1a0
PROFILES=(('Низкий — 60 Мбит/с',72,60),
          ('Средний — 120 Мбит/с',144,120),
          ('Высокий — 180 Мбит/с',216,180))

def constant(reg,value):
    return f'movw {reg},#{value&65535};movt {reg},#{value>>16};'

def assemble(source,address):
    return bytes(Ks(KS_ARCH_ARM,KS_MODE_THUMB).asm(source,addr=address)[0])

def build():
    data=bytearray(0x400)
    source=f'''push {{r4-r6,lr}};mov r4,r0;mov r5,r1;mov r6,r2;
        {constant('r3',b.COPY|1)}blx r3;
        ldrb r0,[r4];cmp r0,#0;bne done;
        ldrb r0,[r4,#1];subs r0,#2;cmp r0,#2;bhi done;
        cmp r6,#2;bls valid;movs r6,#1;
        valid:{constant('r3',RATES)}add r3,r3,r6,lsl #3;
        ldr r0,[r3];ldr r1,[r3,#4];str r0,[r5,#20];str r1,[r5,#24];
        done:mov r0,r5;pop {{r4-r6,pc}};'''
    code=assemble(source,COPY)
    assert len(code)<0x100
    data[:len(code)]=code
    label=assemble(f'''cmp r0,#2;bls valid;movs r0,#1;
        valid:{constant('r1',LABEL_POINTERS)}ldr r0,[r1,r0,lsl #2];bx lr;''',LABEL)
    data[0x100:0x100+len(label)]=label
    cursor=0x200
    for index,(text,maximum,average) in enumerate(PROFILES):
        struct.pack_into('<2I',data,RATES-BASE+index*8,maximum*1000000,average*1000000)
        struct.pack_into('<I',data,LABEL_POINTERS-BASE+index*4,BASE+cursor)
        raw=text.encode('utf-16-le')+b'\0\0'
        data[cursor:cursor+len(raw)]=raw
        cursor+=len(raw)
    return bytes(data),{'artifact_type':'ARM test-harness component, NOT EG firmware',
                        'load_address':hex(BASE),'copy':hex(COPY),'label':hex(LABEL),
                        'menu_wired':False,'persistent_selection':False,
                        'profiles':[{'label':n,'maximum_mbps':m,'average_mbps':a}
                                    for n,m,a in PROFILES]}
