"""Compile the production state machine with mock ZMK callbacks, then run it."""
from pathlib import Path
import subprocess,sys,tempfile

root = Path(__file__).resolve().parent
core = (root/'mom42.c').read_text().split('#include "actions.h"')[1].split('static int pressed(')[0]
queue = (root/'output.inc').read_text().split('static void mom_send(')[1].split('static void mom_output(')[0]
harness = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include "actions.h"
#define ZMK_BLE_PROFILE_COUNT 5
#define ZMK_KEYMAP_LAYERS_LEN 8
#define ZMK_BEHAVIOR_OPAQUE 0
#define ZMK_TRANSPORT_BLE 2
#define BUILD_ASSERT(x) _Static_assert(x,#x)
#define ARRAY_SIZE(x) (sizeof(x)/sizeof(x[0]))
#define BIT(x) (1U<<(x))
enum {HID_USAGE_KEY=7, TAB=43, KP_NUM=83, KP_N1=89,KP_N2,KP_N3,KP_N4,KP_N5,
      KP_N6,KP_N7,KP_N8,KP_N9,KP_N0,LCTRL=224,LSHFT,LALT,LGUI,MOD_LALT=4};
struct zmk_keycode_state_changed {int usage_page,keycode;bool state;};
struct zmk_behavior_binding_event {int64_t timestamp;};
static unsigned layers,lights,profile,clears,output,lock,ignore_leds,ascii_seen;
static int keys[256],trace[1000],count;
static bool is_mod(int page,int k){return k>=224;}
static void mom_key_event(const struct zmk_keycode_state_changed *);
static void report(int k,bool down){
    trace[count++]=down?k:-k;
    keys[k]+=down?1:-1;
    assert(keys[k]>=0);
    if(k==KP_NUM&&down&&!ignore_leds)lock=!lock;
}
static void raise_zmk_keycode_state_changed_from_encoded(int key,bool down,int64_t t){
    report(key,down);
    mom_key_event(&(struct zmk_keycode_state_changed){7,key,down});
}
static int k_uptime_get(void){return 0;}
static void zmk_keymap_layer_activate(int n,bool b){layers|=BIT(n);}
static void zmk_keymap_layer_deactivate(int n,bool b){layers&=~BIT(n);}
static void zmk_keymap_layer_toggle(int n,bool b){layers^=BIT(n);}
static bool zmk_keymap_layer_active(int n){return layers&BIT(n);}
static int zmk_ble_prof_select(int n){profile=n;return 0;}
static int zmk_ble_active_profile_index(void){return profile;}
static void zmk_ble_clear_bonds(void){++clears;}
static void zmk_endpoint_set_preferred_transport(int n){output=n;}
void mom_profile_led(uint8_t n){lights=n+1;}
void mom_ascii(uint8_t n){ascii_seen=n;}
static int mom_endpoint(void){return 1;}
static bool zmk_endpoint_is_connected(void){return true;}
static int zmk_hid_indicators_get_current_profile(void){return lock;}
static void k_msleep(int ms){}
static void zmk_endpoint_send_report(int page){}
static void zmk_hid_masked_modifiers_set(int m){}
static void zmk_hid_masked_modifiers_clear(void){}
static void hid_listener_keycode_pressed(const struct zmk_keycode_state_changed *e){report(e->keycode,true);}
static void hid_listener_keycode_released(const struct zmk_keycode_state_changed *e){report(e->keycode,false);}
static struct zmk_keycode_state_changed zmk_keycode_state_changed_from_encoded(int k,bool down,int t){
    return (struct zmk_keycode_state_changed){7,k,down};
}
"""
tests = r"""
#define act(a,b,t) dispatch(a,(struct zmk_behavior_binding_event){t},b)
#define tap(a) do{act(a,true,10);act(a,false,80);}while(0)
#define key(k,b) raise_zmk_keycode_state_changed_from_encoded(k,b,0)
static void clean(void){
    for(int i=0;i<256;i++)assert(keys[i]==0);
    assert(!layers&&!held&&!pending&&!swap_mod);
    count=0;
}
int main(void){
    tap(M_LOCK);assert(layers==2);tap(M_LOCK);clean();
    tap(M_PREFIX_SYM);assert(layers==4);mom_press(2,12);tap(M_PREFIX_MORE);
    assert(layers==8);mom_press(3,15);tap(91);assert(ascii_seen==91);clean();
    act(M_PREFIX_FUN,1,0);mom_press(4,15);assert(layers==16);act(M_PREFIX_FUN,0,90);clean();
    for(int l=M_SYM;l<=M_NAV;l+=3){
        act(l,1,0);tap(M_CTRL);tap(M_SHIFT);act(l,0,200);
        assert(keys[LCTRL]&&keys[LSHFT]);key(23,true);key(23,false);
        assert(trace[2]==23);clean();
    }
    act(M_NAV,1,0);tap(M_WIN);tap(M_WIN);act(M_NAV,0,90);clean();
    act(M_NAV,1,0);tap(M_WIN);act(M_NAV,0,80);tap(M_NAV);clean();
    act(M_NAV,1,0);act(M_CTRL,1,0);act(M_NAV,0,20);key(6,1);key(6,0);
    assert(keys[LCTRL]);act(M_CTRL,0,70);clean();
    act(M_NAV,1,0);tap(M_WINDOWS);tap(M_WINDOWS);assert(keys[LALT]==1);
    act(M_NAV,0,300);clean();
    for(int pos=1;pos<=17;pos+=16){
        act(M_NAV,1,0);tap(M_WINDOWS);assert(keys[LALT]);mom_press(M_NAV,pos);
        assert(!keys[LALT]&&!swap_mod);act(M_NAV,0,300);clean();
    }
    act(M_SYM,1,0);act(M_SYS,1,700);assert(layers==132);
    for(int i=0;i<5;i++){tap(M_PROFILE+i);assert(profile==i&&lights==i+1&&output==2);}
    tap(M_CLEAR);assert(!clears);act(M_CLEAR,1,1000);act(M_CLEAR,0,3100);assert(clears==1);
    act(M_CLEAR,1,4000);act(M_SYM,0,6010);act(M_CLEAR,0,6100);act(M_SYS,0,6200);
    assert(clears==1);clean();
    for(int state=0;state<2;state++)for(int n=33;n<=126;n++){
        lock=state;mom_decimal(n,1);assert(lock==state);
        int i=state?0:2;assert(trace[i++]==LALT);
        for(int d=1000;d;d/=10){
            int v=n/d%10,k=v?KP_N1+v-1:KP_N0;
            assert(trace[i++]==k);assert(trace[i++]==-k);
        }
        assert(trace[i]==-LALT);clean();
    }
    ignore_leds=1;lock=0;mom_decimal(44,1);assert(count==4&&trace[2]==KP_NUM);clean();
    puts("Mom42: layer, modifier, profile, deletion guard and decimal input tests passed");
}
"""
with tempfile.TemporaryDirectory() as d:
    path=Path(d)/'test.c'
    path.write_text(harness+core+'static void mom_send('+queue+tests)
    exe=path.with_suffix('.exe')
    subprocess.run([*(sys.argv[1:] or ['cc']),'-std=c11','-I',str(root),str(path),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
