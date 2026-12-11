#include <assert.h>
#include <stdio.h>

#include "../core/dml_nikon_menu_contract.h"

static void test_confirmed_raw_to_logical_translation(void) {
    DmlNikonButtonRecord record = {0};
    DmlNikonMenuLogicalEvent event = {0};

    record.code = 0x000Bu;
    assert(dml_nikon_menu_logical_event(&record, &event) == 1);
    assert(event.raw_code == 0x000Bu);
    assert(event.logical_id == 0x1Bu);

    record.code = 0x000Cu;
    record.value_1 = 0u;
    assert(dml_nikon_menu_logical_event(&record, &event) == 1);
    assert(event.logical_id == 0x01u);

    record.code = 0x0010u;
    assert(dml_nikon_menu_logical_event(&record, &event) == 1);
    assert(event.logical_id == 0x05u);
}

static void test_unmapped_and_out_of_range_are_rejected(void) {
    DmlNikonButtonRecord record = {0};
    DmlNikonMenuLogicalEvent event = {0};

    record.code = 0x0008u;
    assert(dml_nikon_menu_logical_event(&record, &event) == 0);
    record.code = 0x003Bu;
    assert(dml_nikon_menu_logical_event(&record, &event) == 0);
    assert(dml_nikon_menu_logical_event(NULL, &event) == 0);
    assert(dml_nikon_menu_logical_event(&record, NULL) == 0);
}

static void test_state_and_parameter_paths(void) {
    DmlNikonButtonRecord record = {.code = 11u, .value_1 = 1u};
    DmlMenuTrace out;
    assert(!dml_nikon_menu_trace(NULL, 0u, &out));
    assert(!dml_nikon_menu_trace(&record, 0u, NULL));
    assert(dml_nikon_menu_trace(&record, 1u, &out));
    assert(out.view_slot == 0x44u && out.table_method.rom_target == 0x90077CBCu);
    assert(dml_nikon_menu_trace(&record, 2u, &out));
    assert(out.view_slot == 0x4Cu && out.result == DML_MENU_RUNTIME_BRANCH);
    assert(out.table_method.rom_target == 0u);
    record.value_1 = 0u;
    assert(dml_nikon_menu_trace(&record, 0u, &out));
    assert(out.view_slot == 0x48u && out.table_method.rom_target == 0x90255B6Cu);
    assert(dml_nikon_menu_trace(&record, UINT32_MAX, &out));
    assert(out.view_slot == 0x50u && out.result == DML_MENU_RUNTIME_BRANCH);
    record.value_1 = 2u;
    assert(dml_nikon_menu_trace(&record, 0u, &out));
    assert(out.result == DML_MENU_FILTERED && out.view_slot == 0u);
    record.code = 0x2Bu;
    assert(dml_nikon_menu_trace(&record, 0u, &out));
    assert(out.logical_id == 22u && out.view_slot == 0x48u && out.result == DML_MENU_TABLE_BYPASS);
    record.value_2 = 42u;
    assert(dml_nikon_menu_trace(&record, 0u, &out));
    assert(out.param_0c == 1u && out.param_18 == 1u && out.param_1c == 42u);
    assert(out.table_method.vtable_slot_offset == 0x184u);
    record.code = 12u;
    record.value_1 = 1u;
    assert(dml_nikon_menu_trace(&record, 0u, &out));
    assert(out.result == DML_MENU_RUNTIME_BRANCH && out.alternative_slot == 0x114u);
    assert(out.table_method.vtable_slot_offset == 0x12Cu);
    record.code = 0xFFFFu;
    assert(dml_nikon_menu_trace(&record, 0u, &out));
    assert(out.result == DML_MENU_UNMAPPED && !out.logical_id && !out.view_slot);
}

int main(void) {
    test_state_and_parameter_paths();
    test_confirmed_raw_to_logical_translation();
    test_unmapped_and_out_of_range_are_rejected();
    puts("All Nikon menu-contract tests passed.");
    return 0;
}
