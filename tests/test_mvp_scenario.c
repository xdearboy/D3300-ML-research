#include <assert.h>
#include <string.h>

#include "../payload/dml_payload.h"

typedef struct {
    int allow_load;
    int loads;
    int unloads;
    int events;
    int menu_actions;
} MvpModuleState;

static int module_load(void *ctx, const DmlCameraAPI *api) {
    (void)api;
    MvpModuleState *state = ctx;
    state->loads++;
    return state->allow_load;
}

static void module_unload(void *ctx, const DmlCameraAPI *api) {
    (void)api;
    MvpModuleState *state = ctx;
    state->unloads++;
}

static void module_event(void *ctx, const DmlEvent *event, const DmlCameraAPI *api) {
    (void)event;
    (void)api;
    MvpModuleState *state = ctx;
    state->events++;
}

static void module_menu_action(void *ctx, uint32_t millis, const DmlCameraAPI *api) {
    (void)millis;
    (void)api;
    MvpModuleState *state = ctx;
    state->menu_actions++;
}

static void test_event_menu_action_and_osd(void) {
    DmlNikonRelayTable relay;
    DmlNikonButtonState buttons = {0};
    DmlDrawBufferTable buffers;
    DmlPayloadEnv payload;
    MvpModuleState state = {.allow_load = 1};
    DmlCameraAPI api = {0};
    DmlModule module = {
        .abi_version = DML_ABI_VERSION,
        .name = "mvp-test",
        .on_load = module_load,
        .on_unload = module_unload,
        .on_event = module_event,
        .state = &state,
    };

    dml_nikon_relay_init(&relay);
    dml_draw_buffer_init(&buffers);
    int buffer = dml_draw_buffer_create(&buffers, 720, 480);
    assert(buffer >= 0);
    assert(dml_draw_buffer_select(&buffers, buffer) == 0);
    assert(dml_payload_init(&payload, &relay, &buttons, &buffers, &api) == 0);

    state.allow_load = 0;
    assert(dml_register(&payload.runtime, &module) == 0);
    assert(payload.runtime.count == 0);
    assert(state.loads == 1 && state.unloads == 0);

    state.allow_load = 1;
    assert(dml_register(&payload.runtime, &module) == 1);
    assert(state.loads == 2 && payload.runtime.count == 1);
    assert(dml_menu_add(&payload.menu, (DmlMenuItem){
        .label = "MVP ACTION",
        .tab = DML_TAB_SHOOT,
        .state = &state,
        .activate = module_menu_action,
    }) == 1);

    DmlNikonButtonRecord record = {
        .code = DML_NIKON_BTN_CODE_MENU_CANDIDATE,
        .value_1 = 1,
    };
    payload.current_millis = 10;
    dml_nikon_button_state_write(&buttons, &record);
    dml_nikon_relay_dispatch(&relay, payload.relay_token);
    dml_payload_on_tick(&payload, 510);
    assert(payload.menu.visible == 1);
    assert(state.events >= 2);
    assert(buffers.entries[buffer].pixels[0] != 0);

    record.code = DML_NIKON_BTN_CODE_OK_CANDIDATE;
    dml_nikon_button_state_write(&buttons, &record);
    dml_nikon_relay_dispatch(&relay, payload.relay_token);
    assert(state.menu_actions == 1);
    assert(state.events >= 3);

    assert(dml_payload_shutdown(&payload) == 0);
    assert(payload.runtime.count == 0);
    assert(state.unloads == 1);
    dml_draw_buffer_cleanup(&buffers);
}

int main(void) {
    test_event_menu_action_and_osd();
    return 0;
}
