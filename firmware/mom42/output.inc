// SPDX-License-Identifier: MIT
// Included by hid_listener.c in the isolated Mom42 build. Keep ordinary
// reports and decimal Alt input in a single FIFO: fast typing must not send
// the next letter while Windows still sees Alt down.
#include <zmk/hid_indicators.h>
#include <dt-bindings/zmk/keys.h>

struct mom_report {
    struct zmk_keycode_state_changed ev;
    uint8_t ascii;
    int endpoint;
};

K_MSGQ_DEFINE(mom_reports, sizeof(struct mom_report), 96, 4);

static int mom_endpoint(void) {
    return zmk_endpoint_instance_to_index(zmk_endpoint_get_selected());
}

static void mom_enqueue(const struct zmk_keycode_state_changed *ev) {
    struct mom_report r = {.ev = *ev, .endpoint = mom_endpoint()};
    k_msgq_put(&mom_reports, &r, K_FOREVER);
}

void mom_ascii(uint8_t code) {
    struct mom_report r = {.ascii = code, .endpoint = mom_endpoint()};
    k_msgq_put(&mom_reports, &r, K_FOREVER);
}

static void mom_send(const struct zmk_keycode_state_changed *ev) {
    if (ev->state) hid_listener_keycode_pressed(ev);
    else hid_listener_keycode_released(ev);
}

static void mom_emit(uint32_t key, bool press) {
    struct zmk_keycode_state_changed ev =
        zmk_keycode_state_changed_from_encoded(key, press, k_uptime_get());
    mom_send(&ev);
    k_msleep(9);
}

static void mom_tap(uint32_t key) {
    mom_emit(key, true);
    mom_emit(key, false);
}

static bool num_on(void) {
    return (zmk_hid_indicators_get_current_profile() & BIT(0)) != 0;
}

static bool mom_numlock(bool target, int dest) {
    if (mom_endpoint() != dest) return false;
    if (num_on() == target) return true;
    mom_tap(KP_NUM);
    for (int n = 0; n < 30 && mom_endpoint() == dest; ++n) {
        if (num_on() == target) return true;
        k_msleep(10);
    }
    return false;
}

static void mom_decimal(uint8_t code, int dest) {
    static const uint32_t digits[] = { KP_N0, KP_N1, KP_N2, KP_N3, KP_N4,
                                       KP_N5, KP_N6, KP_N7, KP_N8, KP_N9 };
    if (dest != mom_endpoint() || !zmk_endpoint_is_connected()) return;
    bool restore = !num_on();
    // Fail closed when the host does not acknowledge Num Lock. Otherwise
    // keypad events could become navigation commands in a spreadsheet.
    if (restore && !mom_numlock(true, dest)) {
        if (dest == mom_endpoint()) mom_tap(KP_NUM);
        return;
    }
    zmk_hid_masked_modifiers_set(0xff);
    // The Alt key must reach the host even when other modifiers were down.
    zmk_hid_masked_modifiers_set(0xff & ~MOD_LALT);
    mom_emit(LALT, true);
    for (int divisor = 1000; divisor; divisor /= 10) {
        if (dest != mom_endpoint()) break;
        mom_tap(digits[(code / divisor) % 10]);
    }
    mom_emit(LALT, false);
    zmk_hid_masked_modifiers_clear();
    zmk_endpoint_send_report(HID_USAGE_KEY);
    if (restore) mom_numlock(false, dest);
}

static void mom_output(void *p1, void *p2, void *p3) {
    struct mom_report r;
    while (true) {
        k_msgq_get(&mom_reports, &r, K_FOREVER);
        if (r.endpoint != mom_endpoint()) continue;
        if (r.ascii) mom_decimal(r.ascii, r.endpoint);
        else mom_send(&r.ev);
    }
}

K_THREAD_DEFINE(mom_writer, 3072, mom_output, NULL, NULL, NULL, 4, 0, 0);
