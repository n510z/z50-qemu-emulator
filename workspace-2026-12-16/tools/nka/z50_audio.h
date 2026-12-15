/* SPDX-License-Identifier: GPL-3.0-or-later
 * Sound output for NKA applications on the Nikon Z50 C2.60: 48 kHz, 16 bit, to the camera speaker.
 * docs/research/AUDIO-STACK-RU.md has the evidence. NOT verified on the camera (first trial = NES.NKA S142).
 *
 * The camera has one PCM stream (BAudioService, messages 0x420401xx to 0x100dbc02). In movie mode the
 * microphone owns it (driver state 5). This file does what the camera itself does when Play is pressed
 * and when it returns to shooting, with the values the camera used (read over USB, reports/s141):
 *   start: 0x108 stop the microphone -> 0x103 format {5, 1, 5, 0} -> 0x102 speaker volume -> 0x109 ring
 *          (4 blocks of 0x17760 bytes, loop) -> 0x105 open and start
 *   stop:  0x107 -> state 1 -> the microphone back with the values saved from RAM before the stop:
 *          0x104 format -> 0x109 its ring -> 0x101 its gains -> 0x106 start
 * Every step checks the driver state byte; after a refused or unanswered step no further message is sent.
 * The ring is played in a loop from memory. The driver reports each finished block (0.5 s); the place of
 * the player between two reports comes from the kernel clock. Samples are written 60 ms ahead of it.
 */
#ifndef NKA_Z50_AUDIO_H
#define NKA_Z50_AUDIO_H
#include "z50.h"

#define AUDIO_RATE         48000u
#define AUDIO_BLOCK_BYTES  0x17760u               /* the camera's own block: 24024 stereo frames */
#define AUDIO_BLOCKS       4u
#define AUDIO_BLOCK_FRAMES (AUDIO_BLOCK_BYTES / 4u)
#define AUDIO_RING_FRAMES  (AUDIO_BLOCK_FRAMES * AUDIO_BLOCKS)
#define AUDIO_LEAD         2880u                  /* frames written ahead of the player: 60 ms */
#define AUDIO_LEAD_MIN     960u
#define AUDIO_LEAD_MAX     5760u
#define AUDIO_VOLUME_MAX   10u                    /* our scale; the codec gets 3 units per step (camera: 15..30) */

#define AUDIO_STATE   (*(volatile uint8_t *)0xc1808b51u)   /* 1 idle, 2 output format set, 3 playing, 4/5 microphone */
#define AUDIO_RING_OK (*(volatile uint32_t *)0xc1808b64u)
#define AUDIO_DRIVER  ((volatile uint8_t *)0xc1808b00u)
#define AUDIO_RING    ((volatile uint32_t *)0xc1d497dcu)   /* 8 words of the last 0x109 */
#define AUDIO_GAINS   ((volatile uint8_t *)0xc1d4981cu)    /* microphone paths of the last 0x101 */

typedef struct {
    uint32_t link[3];
    void (*reply)(uint32_t code, void *context);
    uint32_t code;
    void *parameters;
    void *context;
} audio_message_t;

static struct {
    uint8_t *memory;
    int16_t *ring;
    uint32_t write, started, resyncs;
    volatile uint32_t block, stamp, reports, answer;
    uint8_t active, dead, microphone, failed;      /* microphone = driver state found at the start (4 or 5) */
    uint8_t opened;                                /* the output format is ours: 0x103 was accepted */
    uint8_t mic_format[4], mic_select, mic_gain[25];
    uint32_t mic_level, mic_monitor, mic_meter, mic_ring[8];
    uint32_t parameters[10];
    audio_message_t message;
    uint8_t trace[48];                             /* pairs: step, driver state after it */
    uint32_t traced;
} audio;

static void audio_trace(uint8_t step)
{
    if (audio.traced + 2u <= sizeof audio.trace) {
        audio.trace[audio.traced++] = step;
        audio.trace[audio.traced++] = AUDIO_STATE;
    }
}

static void audio_reply(uint32_t code, void *context)          /* runs in the sound driver task */
{
    (void)context;
    audio.answer = code;
}

static void audio_block_done(uint32_t address, uint32_t unused, uint32_t index, uint32_t zero)   /* driver task */
{
    (void)address; (void)unused; (void)zero;
    audio.block = index;
    audio.stamp = z50_ms();
    audio.reports++;
}

/* One message to the driver. answered = the driver calls back when the command is done (all but 0x107 and
 * 0x108, whose callback pointer the driver would keep after our memory is gone: those are watched by state). */
static int audio_send(const app_api_t *api, uint32_t code, int answered)
{
    if (audio.dead) { return 0; }
    audio.answer = 0;
    audio.message.link[0] = audio.message.link[1] = audio.message.link[2] = 0;
    audio.message.reply = answered ? audio_reply : 0;
    audio.message.code = code;
    audio.message.parameters = audio.parameters;
    audio.message.context = 0;
    ((int32_t (*)(void *))0x100dbc03u)(&audio.message);
    for (uint32_t i = 0; answered && audio.answer != code; i++) {
        if (i == 1000u) { audio.dead = 1; return 0; }
        api->tk_dly_tsk(2);
    }
    return 1;
}

static int audio_wait_state(const app_api_t *api, uint8_t state)
{
    for (uint32_t i = 0; AUDIO_STATE != state; i++) {
        if (i == 1000u) { audio.dead = 1; return 0; }
        api->tk_dly_tsk(2);
    }
    return 1;
}

static void audio_clear(const app_api_t *api)
{
    for (uint32_t i = 0; i < 10u; i++) { audio.parameters[i] = 0; }
    (void)api;
}

/* level 0..AUDIO_VOLUME_MAX; works while the output is open (driver states 2 and 3). */
static int audio_volume(const app_api_t *api, uint32_t level)
{
    uint8_t *p = (uint8_t *)audio.parameters, units = (uint8_t)((level > AUDIO_VOLUME_MAX ? AUDIO_VOLUME_MAX : level) * 3u);
    if (AUDIO_STATE != 2 && AUDIO_STATE != 3) { return 0; }
    audio_clear(api);
    p[4] = 1;                                    /* the speaker path; the other two stay closed, as in the player */
    p[8] = p[10] = p[11] = units;
    return audio_send(api, 0x42040102u, 1) && audio.parameters[3] == 1;
}

static void audio_silence(const app_api_t *api)
{
    if (!audio.ring) { return; }
    api->bzero(audio.ring, AUDIO_RING_FRAMES * 4u);
    api->cache_clean(audio.ring, AUDIO_RING_FRAMES * 4u);
}

/* Microphone back (if it was running) after the output is closed. */
static void audio_stop(const app_api_t *api)
{
    uint8_t *p = (uint8_t *)audio.parameters;
    audio.active = 0;
    if (audio.dead) { return; }
    if (audio.opened && (AUDIO_STATE == 2 || AUDIO_STATE == 3)) {
        audio_clear(api);
        audio_send(api, 0x42040107u, 0);
        if (!audio_wait_state(api, 1)) { audio_trace(0x17); return; }
        audio_trace(7);
        api->tk_dly_tsk(30);
    }
    audio.opened = 0;
    if (!audio.microphone || AUDIO_STATE != 1) { return; }
    audio_clear(api);
    for (uint32_t i = 0; i < 4u; i++) { p[i] = audio.mic_format[i]; }
    audio.parameters[1] = audio.mic_meter;
    int ok = audio_send(api, 0x42040104u, 1) && AUDIO_STATE == 4;
    audio_trace(4);
    if (ok) {
        audio_clear(api);
        for (uint32_t i = 0; i < 8u; i++) { audio.parameters[i] = audio.mic_ring[i]; }
        audio.parameters[3] = 0;
        ok = audio_send(api, 0x42040109u, 1) && AUDIO_RING_OK == 1;
        audio_trace(9);
    }
    if (ok) {
        audio_clear(api);
        p[0] = audio.mic_gain[24];                                   /* +0x18: path set */
        p[4] = audio.mic_gain[0]; p[5] = audio.mic_gain[8]; p[6] = audio.mic_gain[16];
        p[7] = audio.mic_gain[4]; p[8] = audio.mic_gain[5]; p[9] = audio.mic_gain[12]; p[10] = audio.mic_gain[13];
        p[11] = audio.mic_gain[20]; p[12] = audio.mic_gain[21];
        ok = audio_send(api, 0x42040101u, 1);
        audio_trace(1);
    }
    if (ok && audio.microphone == 5) {
        audio_clear(api);
        p[0] = audio.mic_select; p[4] = (uint8_t)audio.mic_level; p[5] = (uint8_t)audio.mic_monitor;
        ok = audio_send(api, 0x42040106u, 1) && AUDIO_STATE == 5;
        audio_trace(6);
    }
    if (!ok) { audio.failed = 0x80; }
    audio.microphone = 0;
}

/* 1 = the speaker stream runs. 0 = no sound (audio.failed = step that refused); the camera state is put back. */
static int audio_start(const app_api_t *api, uint32_t level)
{
    uint8_t *p = (uint8_t *)audio.parameters, state = AUDIO_STATE;
    audio.failed = 0;
    audio_trace(0);
    if (audio.dead || audio.active) { return audio.active; }
    if (!audio.memory) {
        audio.memory = api->malloc(AUDIO_RING_FRAMES * 4u + 0x400u, 0);
        if (!audio.memory) { audio.failed = 0x7f; return 0; }
        audio.ring = (int16_t *)(((uintptr_t)audio.memory + 0x3ffu) & ~(uintptr_t)0x3ffu);
    }
    audio_silence(api);
    if (state == 4 || state == 5) {
        for (uint32_t i = 0; i < 25u; i++) { audio.mic_gain[i] = AUDIO_GAINS[i]; }
        for (uint32_t i = 0; i < 8u; i++) { audio.mic_ring[i] = AUDIO_RING[i]; }
        audio.mic_format[0] = AUDIO_DRIVER[0x4b]; audio.mic_format[1] = AUDIO_DRIVER[0x4c];
        audio.mic_format[2] = AUDIO_DRIVER[0x4e]; audio.mic_format[3] = AUDIO_DRIVER[0x50];
        audio.mic_select = AUDIO_DRIVER[0x44];
        audio.mic_meter = *(volatile uint32_t *)0xc1808b38u;
        audio.mic_level = *(volatile uint32_t *)0xc1808b74u;
        audio.mic_monitor = *(volatile uint32_t *)0xc1808b78u;
        audio_clear(api);
        audio_send(api, 0x42040108u, 0);
        if (!audio_wait_state(api, 1)) { audio.failed = 8; audio_trace(0x18); return 0; }
        audio.microphone = state;
        audio_trace(8);
        api->tk_dly_tsk(30);
    } else if (state != 1) {
        audio.failed = 0x7e;                                         /* the stream is in use: leave it alone */
        return 0;
    }
    audio_clear(api);
    p[0] = 5; p[1] = 1; p[2] = 5;                                    /* 48 kHz, 16 bit, stereo: the player's bytes */
    if (!audio_send(api, 0x42040103u, 1) || AUDIO_STATE != 2) { audio.failed = 3; } else { audio.opened = 1; }
    audio_trace(3);
    if (!audio.failed && !audio_volume(api, level)) { audio.failed = 2; }
    audio_trace(2);
    if (!audio.failed) {
        audio_clear(api);
        audio.parameters[0] = AUDIO_BLOCKS;
        audio.parameters[1] = AUDIO_BLOCK_BYTES;
        audio.parameters[4] = 1;
        audio.parameters[5] = (uint32_t)(uintptr_t)audio.ring;
        audio.parameters[6] = (uint32_t)(uintptr_t)audio_block_done;
        if (!audio_send(api, 0x42040109u, 1) || AUDIO_RING_OK != 1) { audio.failed = 9; }
        audio_trace(9);
    }
    if (!audio.failed) {
        audio_clear(api);
        audio.reports = 0;
        if (!audio_send(api, 0x42040105u, 1) || AUDIO_STATE != 3) { audio.failed = 5; }
        audio.started = z50_ms();
        audio_trace(5);
    }
    if (audio.failed) { audio_stop(api); return 0; }
    audio.write = AUDIO_LEAD;
    audio.active = 1;
    return 1;
}

/* Mono samples of one video frame into the ring, both channels, times `gain` (clipped). */
static void audio_feed(const app_api_t *api, const int16_t *mono, uint32_t count, int32_t gain)
{
    if (!audio.active || !count) { return; }
    uint32_t reports, block, stamp, now = z50_ms();
    do { reports = audio.reports; block = audio.block; stamp = audio.stamp; } while (reports != audio.reports);
    uint32_t player = (reports ? (block + 1u) * AUDIO_BLOCK_FRAMES + (now - stamp) * (AUDIO_RATE / 1000u)
                               : (now - audio.started) * (AUDIO_RATE / 1000u)) % AUDIO_RING_FRAMES;
    uint32_t lead = (audio.write + AUDIO_RING_FRAMES - player) % AUDIO_RING_FRAMES;
    if (lead < AUDIO_LEAD_MIN || lead > AUDIO_LEAD_MAX) {            /* late or early: silence up to the new place */
        audio.write = player;
        for (uint32_t i = 0; i < AUDIO_LEAD; i++) {
            audio.ring[audio.write * 2u] = audio.ring[audio.write * 2u + 1u] = 0;
            audio.write = (audio.write + 1u) % AUDIO_RING_FRAMES;
        }
        api->cache_clean(audio.ring, AUDIO_RING_FRAMES * 4u);
        audio.resyncs++;
    }
    uint32_t first = audio.write;
    for (uint32_t i = 0; i < count; i++) {
        int32_t v = mono[i] * gain;
        v = v > 32767 ? 32767 : v < -32768 ? -32768 : v;
        audio.ring[audio.write * 2u] = audio.ring[audio.write * 2u + 1u] = (int16_t)v;
        audio.write = (audio.write + 1u) % AUDIO_RING_FRAMES;
    }
    if (audio.write > first) {
        api->cache_clean(audio.ring + first * 2u, (audio.write - first) * 4u);
    } else {
        api->cache_clean(audio.ring + first * 2u, (AUDIO_RING_FRAMES - first) * 4u);
        api->cache_clean(audio.ring, audio.write * 4u);
    }
}

static void audio_free(const app_api_t *api)
{
    if (AUDIO_RING[6] == (uint32_t)(uintptr_t)audio_block_done) { AUDIO_RING[6] = 0; }   /* our code goes away */
    if (audio.memory && AUDIO_STATE != 3) { api->free(audio.memory); }
    audio.memory = 0;                              /* a stream that could not be stopped keeps its memory */
    audio.ring = 0;
    audio.active = 0;
}
#endif
