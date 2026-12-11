#include <assert.h>
#include <stdio.h>

#include "../core/dml_ui_logical_event.h"

static void test_proven_logical_routes(void) {
    DmlUiLogicalRoute route = {0};

    assert(dml_ui_logical_route_lookup(0x01u, &route) == 1);
    assert(route.vtable_slot_offset == 0x12Cu);
    assert(route.rom_target == 0x90076FF4u);

    assert(dml_ui_logical_route_lookup(0x05u, &route) == 1);
    assert(route.vtable_slot_offset == 0x130u);
    assert(route.rom_target == 0x90077512u);

    assert(dml_ui_logical_route_lookup(0x1Bu, &route) == 1);
    assert(route.vtable_slot_offset == 0x17Cu);
    assert(route.rom_target == 0x90077CBCu);
    assert(dml_ui_logical_route_lookup(0x1Cu, &route) == 1);
    assert(route.vtable_slot_offset == 0x180u);
    assert(route.rom_target == 0x90255AE6u);
    assert(dml_ui_table_lookup(0x48u, 0x1Bu, &route) == 1);
    assert(route.vtable_slot_offset == 0x1E4u);
    assert(route.rom_target == 0x90255B6Cu);
    assert(dml_ui_table_lookup(0x48u, 16u, &route) == 1);
    assert(route.vtable_slot_offset == 0x1C4u);
    assert(route.rom_target == 0x90255B3Eu);
}

static void test_unknown_or_invalid_lookup(void) {
    DmlUiLogicalRoute route = {0};
    assert(dml_ui_logical_route_lookup(0x00u, &route) == 0);
    assert(dml_ui_logical_route_lookup(0x1Du, &route) == 0);
    assert(dml_ui_logical_route_lookup(23u, &route) == 0);
    assert(dml_ui_table_lookup(0x48u, 22u, &route) == 0);
    assert(dml_ui_table_lookup(0x4Cu, 1u, &route) == 0);
    assert(dml_ui_table_lookup(0x50u, 1u, &route) == 0);
    assert(dml_ui_table_lookup(0x44u, 255u, &route) == 0);
    assert(route.rom_target == 0u);
    assert(dml_ui_logical_route_lookup(0x01u, NULL) == 0);
}

int main(void) {
    unsigned count44 = 0, count48 = 0;
    for (unsigned i = 0; i <= UINT8_MAX; ++i) {
        DmlUiLogicalRoute item;
        count44 += dml_ui_table_lookup(0x44u, (uint8_t)i, &item);
        count48 += dml_ui_table_lookup(0x48u, (uint8_t)i, &item);
    }
    assert(count44 == 26u && count48 == 25u);
    test_proven_logical_routes();
    test_unknown_or_invalid_lookup();
    puts("All host-only logical UI route tests passed.");
    return 0;
}
