"""Apply Mom42 extensions to disposable, pinned dependency checkouts only."""
import sys
from pathlib import Path
from shutil import copyfile

here = Path(__file__).resolve().parent
app, rgb = [Path(x).resolve() for x in sys.argv[1:]]
src = app / "src"

def patch(path, old, new):
    raw = path.read_text(encoding="utf8")
    if new in raw:
        return
    if raw.count(old) != 1:
        raise SystemExit(f"Unexpected dependency revision in {path}: {old!r}")
    path.write_text(raw.replace(old, new), encoding="utf8")

for f in ("actions.h", "mom42.c", "output.inc"):
    copyfile(here / f, src / f)
copyfile(here / "family,mom42.yaml", app / "dts/bindings/behaviors/family,mom42.yaml")
patch(app / "dts/bindings/vendor-prefixes.txt", "moergo\tMoErgo", "moergo\tMoErgo\nfamily\tFamily keyboard")
patch(app / "CMakeLists.txt", "target_sources(app PRIVATE src/keymap.c)",
      "target_sources(app PRIVATE src/keymap.c src/mom42.c)")
patch(src / "keymap.c", "    return zmk_behavior_invoke_binding(binding, event, pressed);",
      """    extern void mom_press(uint8_t layer, uint32_t position);
    if (pressed) mom_press(layer_id, position);
    return zmk_behavior_invoke_binding(binding, event, pressed);""")
patch(src / "hid_listener.c", "int hid_listener(const zmk_event_t *eh) {",
      '#include "output.inc"\n\nint hid_listener(const zmk_event_t *eh) {')
patch(src / "hid_listener.c", """        if (ev->state) {
            hid_listener_keycode_pressed(ev);
        } else {
            hid_listener_keycode_released(ev);
        }""", """        mom_enqueue(ev);
        extern void mom_key_event(const struct zmk_keycode_state_changed *);
        mom_key_event(ev);""")
widget = rgb / "src/widget.c"
patch(widget, "static void indicate_connectivity_internal(void) {", """
#if IS_ENABLED(CONFIG_ZMK_SPLIT_ROLE_CENTRAL)
static bool profile_selected;
void mom_profile_led(uint8_t index) {
    profile_selected = true;
    struct blink_item b = {.duration_ms = 120, .color = 4, .sleep_ms = 140};
    for (int i = 0; i <= index; ++i) k_msgq_put(&led_msgq, &b, K_NO_WAIT);
    indicate_connectivity();
}
#endif
static void indicate_connectivity_internal(void) {""")
patch(widget, "    switch (zmk_endpoint_get_selected().transport) {", """
#if IS_ENABLED(CONFIG_ZMK_SPLIT_ROLE_CENTRAL)
    if (profile_selected && zmk_endpoint_get_preferred_transport() == ZMK_TRANSPORT_BLE) {
        blink.color = zmk_ble_active_profile_is_connected() ? 2 :
                      (zmk_ble_active_profile_is_open() ? 3 : 1);
        k_msgq_put(&led_msgq, &blink, K_NO_WAIT);
        return;
    }
#endif
    switch (zmk_endpoint_get_selected().transport) {""")
patch(widget, "    uint8_t index = zmk_keymap_highest_layer_active();\n\n    if (led_layer_color",
      """    uint8_t index = zmk_keymap_highest_layer_active();
    /* Only latched NUM lights up, including its temporary FUN overlay. */
    if (index != 7) index = zmk_keymap_layer_locked(1) ? 1 : 0;

    if (led_layer_color""")
