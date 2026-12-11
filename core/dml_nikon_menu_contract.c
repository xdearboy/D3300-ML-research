#include "dml_nikon_menu_contract.h"

/* Raw queue code -> logical menu ID, copied from the audited 59-byte TBB.
 * Zero represents the ROM default/no-logical-event path. */
static const uint8_t k_raw_to_logical[59] = {
    23u, 13u, 15u, 16u, 17u, 18u, 19u, 20u, 0u, 0u,
    21u, 27u, 1u, 2u, 3u, 4u, 5u, 6u, 7u, 8u,
    9u, 10u, 11u, 12u, 26u, 25u, 28u, 0u, 33u, 34u,
    35u, 36u, 37u, 38u, 39u, 40u, 41u, 42u, 43u, 44u,
    14u, 0u, 0u, 22u, 0u, 0u, 0u, 0u, 0u, 0u,
    0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u, 24u,
};

int dml_nikon_menu_logical_event(
    const DmlNikonButtonRecord *record,
    DmlNikonMenuLogicalEvent *out_event
) {
    uint8_t logical_id;

    if (!record || !out_event || record->code >= 59u) {
        return 0;
    }
    logical_id = k_raw_to_logical[record->code];
    if (logical_id == 0u) {
        return 0;
    }
    out_event->raw_code = record->code;
    out_event->logical_id = logical_id;
    return 1;
}

int dml_nikon_menu_trace(const DmlNikonButtonRecord *record, uint32_t state_word,
                         DmlMenuTrace *out) {
    if (!record || !out) {
        return 0;
    }
    DmlNikonMenuLogicalEvent event;
    *out = (DmlMenuTrace){0};
    if (!dml_nikon_menu_logical_event(record, &event)) {
        out->result = DML_MENU_UNMAPPED;
        return 1;
    }
    out->logical_id = event.logical_id;
    if (event.raw_code == 0x2Bu) {
        /* The only translator result 1. See 0x90032C4E..0x90032C72. */
        out->param_0c = record->value_2 != 0u;
        out->param_18 = record->value_1 != 0u;
        out->param_1c = record->value_2;
    } else {
        if (record->value_1 > 1u) {
            out->result = DML_MENU_FILTERED;
            return 1;
        }
        out->param_0c = record->value_1;
        out->param_18 = 1u;
    }
    if (out->param_0c) {
        out->view_slot = state_word <= 1u ? 0x44u : 0x4Cu;
    } else {
        out->view_slot = state_word == 0u ? 0x48u : 0x50u;
    }
    if (out->view_slot == 0x4Cu || out->view_slot == 0x50u) {
        out->result = DML_MENU_RUNTIME_BRANCH;
        return 1;
    }
    out->result = dml_ui_table_lookup(out->view_slot, event.logical_id, &out->table_method)
        ? DML_MENU_TABLE_METHOD : DML_MENU_TABLE_BYPASS;
    if (out->view_slot == 0x44u &&
        (event.logical_id == 1u || event.logical_id == 9u || event.logical_id == 10u)) {
        out->alternative_slot = 0x114u;
        out->result = DML_MENU_RUNTIME_BRANCH;
    }
    return 1;
}
