/* Research pseudocode, NOT Nikon source and NOT a patch/build input.
 * Stock EG SHA-256:
 * 57e834fac8f921c18c99abe0b1469edbaca71cb1957794bb9f138bd223d30fc1
 * Validate with emulator/kept_data_lab.py and the QEMU reports linked below.
 * Function signatures below describe meaning; they are not recovered ABIs.
 */
#include <stdint.h>

enum kept_event {
    KEPT_INITIAL_RESPONSE = 0x03020001,
    KEPT_TWO_SECTIONS     = 0x03020005,
    KEPT_SECOND_SECTION   = 0x03020006,
    KEPT_INITIAL_FAILURE  = 0x03020007,
    KEPT_READY            = 0x03020008
};

/* Host-independent description of four ARM32 words, not host C pointers. */
struct kept_sections {
    uint32_t primary_guest_pointer;
    uint32_t primary_length;
    uint32_t secondary_guest_pointer;
    uint32_t secondary_length;
};

extern int native_data_copy_in(uint32_t id, uint32_t length, uint32_t guest_pointer);
extern void native_property_set(uint32_t id, uint32_t value, uint32_t arg2,
                                const char *debug_source, uint32_t debug_line);
extern void native_failure_flag(uint32_t flag);
extern uint32_t native_property_get(uint32_t id);
extern void native_sleep_ms(uint32_t ms);
extern void native_continue_capture_startup(void);

/* 0x101e500e (Thumb pointer 0x101e500f).
 * 0x101e5010 is only PUSH: entering there skips the event-base LDR.
 * Source-name string at 0x101e51c0 is "DataServiceKeptData.c".
 */
static void kept_data_notification(uint32_t event, const struct kept_sections *data)
{
    switch (event) {
    case KEPT_TWO_SECTIONS:
        if (!native_data_copy_in(0x32, data->primary_length, data->primary_guest_pointer))
            return;
        /* fall through: second section is copied after the first */
    case KEPT_SECOND_SECTION:
        native_data_copy_in(0x33, data->secondary_length, data->secondary_guest_pointer);
        return;
    case KEPT_INITIAL_FAILURE:
        native_failure_flag(0x100); /* 0x1017f6e0 -> RTOS flag service */
        return;
    case KEPT_READY:
        native_property_set(0x3400, 1, 1, "DataServiceKeptData.c", 0x26f);
        return;
    default:
        return;
    }
}

/* Meaning of 0x10068996. The notification return value is ignored.
 * Ready follows delivery; it is not proof that sensor calibration is valid.
 */
static void initial_response(uint32_t event, uint32_t available,
                             const struct kept_sections *sections)
{
    if (event != KEPT_INITIAL_RESPONSE)
        return;
    if (available) {
        kept_data_notification(KEPT_TWO_SECTIONS, sections);
        kept_data_notification(KEPT_READY, 0);
    } else {
        kept_data_notification(KEPT_INITIAL_FAILURE, 0);
    }
}

/* Only the wait within 0x101fe95c, not the entire CAPST task. */
static void capture_startup_wait_fragment(void)
{
    while (native_property_get(0x3400) == 0)
        native_sleep_ms(5);
    native_continue_capture_startup(); /* observed PC 0x101fe9ae */
}
