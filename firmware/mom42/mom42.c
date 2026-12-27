// SPDX-License-Identifier: MIT
// Layer numbers follow the keymap. Only the central evaluates the layout.
#define DT_DRV_COMPAT family_mom42
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <drivers/behavior.h>
#include <zmk/keymap.h>
#include <zmk/events/keycode_state_changed.h>
#include <zmk/ble.h>
#include <zmk/endpoints.h>
#include <dt-bindings/zmk/keys.h>
#include "actions.h"

void mom_ascii(uint8_t code);
void mom_profile_led(uint8_t index);

BUILD_ASSERT(ZMK_BLE_PROFILE_COUNT >= 5);
BUILD_ASSERT(ZMK_KEYMAP_LAYERS_LEN == 8);

static void send_key(uint32_t key, bool down) {
    raise_zmk_keycode_state_changed_from_encoded(key, down, k_uptime_get());
}

// A held one-shot remains usable as a normal modifier even after leaving NAV.
// A released one-shot expires on the next non-modifier press or layer entry.
static const uint32_t modifiers[] = {LGUI, LALT, LCTRL, LSHFT};
static uint8_t held, pending, used;
static uint32_t swap_mod;
static bool sym_down;
static bool clear_armed;
static int64_t clear_at;
static int clear_profile;

static void finish_pending(void) {
    uint8_t mask = pending;
    pending = 0;
    for (int i = 0; i < ARRAY_SIZE(modifiers); i++)
        if (mask & BIT(i)) send_key(modifiers[i], false);
}

void mom_key_event(const struct zmk_keycode_state_changed *ev) {
    if (ev->state && !is_mod(ev->usage_page, ev->keycode)) {
        used |= held;
        finish_pending();
    }
}

static void sticky(int i, bool down) {
    uint8_t mask = BIT(i);
    if (down) {
        if (pending & mask) {
            pending &= ~mask;
            send_key(modifiers[i], false);
        } else {
            held |= mask;
            used &= ~mask;
            send_key(modifiers[i], true);
        }
    } else if (held & mask) {
        held &= ~mask;
        if (used & mask) send_key(modifiers[i], false);
        else pending |= mask;
    }
}

static void stop_swap(void) {
    if (swap_mod) send_key(swap_mod, false);
    swap_mod = 0;
}

// Prefix state is distinct from the momentary thumb keys. A left prefix
// tapped alone stays active for one press. A held prefix supports a series.
static uint8_t prefix, armed;
static bool prefix_used;
static int64_t started;
static void cancel_armed(void) {
    if (armed) zmk_keymap_layer_deactivate(armed, false);
    armed = 0;
}

// Called after ZMK snapshots the active layers. Key-up still resolves
// through the original layer, even if a one-shot layer has gone away.
void mom_press(uint8_t layer, uint32_t position) {
    if (prefix) prefix_used = true;
    cancel_armed();
    if (layer == M_NAV && position != 1 && position != 2 && position != 16) stop_swap();
}

static void left_prefix(uint8_t layer, bool down, int64_t time) {
    if (down) {
        finish_pending();
        prefix = layer;
        prefix_used = false;
        started = time;
        zmk_keymap_layer_activate(layer, false);
    } else if (prefix == layer) {
        if (prefix_used || time - started >= 280)
            zmk_keymap_layer_deactivate(layer, false);
        else armed = layer;
        prefix = 0;
    }
}

static int dispatch(uint32_t action, struct zmk_behavior_binding_event ev, bool down) {
    if (action >= 33 && action <= 126) {
        if (down) {
            finish_pending();
            mom_ascii(action);
        }
    } else if (action >= M_WIN && action <= M_SHIFT) {
        sticky(action - M_WIN, down);
    } else if (action == M_TABS || action == M_WINDOWS) {
        uint32_t mod = action == M_TABS ? LCTRL : LALT;
        if (down && swap_mod != mod) {
            stop_swap();
            swap_mod = mod;
            send_key(mod, true);
        }
        send_key(TAB, down);
    } else if (action >= M_PROFILE && action < M_PROFILE + 5) {
        if (down) {
            uint8_t index = action - M_PROFILE;
            clear_armed = false;
            if (zmk_ble_prof_select(index) >= 0) {
                zmk_endpoint_set_preferred_transport(ZMK_TRANSPORT_BLE);
                mom_profile_led(index);
            }
        }
    } else if (action == M_CLEAR) {
        if (down) {
            clear_at = ev.timestamp;
            clear_armed = true;
            clear_profile = zmk_ble_active_profile_index();
        } else {
            if (clear_armed && zmk_keymap_layer_active(M_SYS) &&
                clear_profile == zmk_ble_active_profile_index() &&
                ev.timestamp - clear_at >= 2000) zmk_ble_clear_bonds();
            clear_armed = false;
        }
    } else if (action >= M_PREFIX_SYM && action <= M_PREFIX_MORE) {
        left_prefix(action == M_PREFIX_SYM ? M_SYM :
                    action == M_PREFIX_FUN ? M_FUN : M_SYM2, down, ev.timestamp);
    } else if (action == M_LOCK) {
        if (down) {
            finish_pending();
            zmk_keymap_layer_toggle(M_NUM, true);
        }
    } else if (action >= M_NUM && action <= M_SYS) {
        if (down) {
            finish_pending();
            if (action == M_SYS && !sym_down) return ZMK_BEHAVIOR_OPAQUE;
            if (action == M_SYM) sym_down = true;
            zmk_keymap_layer_activate(action, false);
        } else {
            if (action == M_NAV) stop_swap();
            if (action == M_SYM) {
                sym_down = false;
                zmk_keymap_layer_deactivate(M_SYS, false);
            }
            if (action == M_SYS || action == M_SYM) clear_armed = false;
            zmk_keymap_layer_deactivate(action, false);
        }
    }
    return ZMK_BEHAVIOR_OPAQUE;
}

static int pressed(struct zmk_behavior_binding *b, struct zmk_behavior_binding_event ev) {
    return dispatch(b->param1, ev, true);
}
static int released(struct zmk_behavior_binding *b, struct zmk_behavior_binding_event ev) {
    return dispatch(b->param1, ev, false);
}
static const struct behavior_driver_api api = {
    .binding_pressed = pressed,
    .binding_released = released,
};
BEHAVIOR_DT_INST_DEFINE(0, NULL, NULL, NULL, NULL, POST_KERNEL,
                        CONFIG_KERNEL_INIT_PRIORITY_DEFAULT, &api);
