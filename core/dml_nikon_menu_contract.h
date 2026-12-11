#ifndef DML_NIKON_MENU_CONTRACT_H
#define DML_NIKON_MENU_CONTRACT_H

#include <stdint.h>

#include "dml_nikon_adapter.h"
#include "dml_ui_logical_event.h"

/*
 * Host-only representation of the verified TBB at 0x90252DAA in D3300 C 1.02.
 * It translates a normalized queue-record code (0..58) to a logical UI ID.
 * Neither side of this contract identifies a physical camera control, a GPIO pin,
 * or a safe firmware integration point.
 */
typedef struct {
    uint16_t raw_code;
    uint8_t logical_id;
} DmlNikonMenuLogicalEvent;

/*
 * Translate record->code using the 59-entry ROM table at 0x90252DAA.
 * Returns 1 for a mapped logical ID and 0 for an unmapped/out-of-range code.
 * `value_1` and all physical-control semantics are intentionally ignored.
 */
int dml_nikon_menu_logical_event(
    const DmlNikonButtonRecord *record,
    DmlNikonMenuLogicalEvent *out_event
);

/* Conditional host trace. Assumes a successful factory, a top-menu view,
 * non-null view+0x28 and an unchanged vtable at the point of dispatch.
 * state_word is the second result from query 5 or zero on query failure.
 * No physical input meaning is inferred. */
typedef enum {
    DML_MENU_UNMAPPED,
    DML_MENU_FILTERED,
    DML_MENU_TABLE_BYPASS,
    DML_MENU_TABLE_METHOD,
    DML_MENU_RUNTIME_BRANCH
} DmlMenuTraceResult;

typedef struct {
    DmlMenuTraceResult result;
    uint8_t logical_id;
    uint32_t param_0c;
    uint32_t param_18;
    uint32_t param_1c;
    uint16_t view_slot;
    uint16_t alternative_slot; /* +0x114 when +0x100 returns zero */
    DmlUiLogicalRoute table_method; /* conditional on reaching the TBB */
} DmlMenuTrace;

int dml_nikon_menu_trace(const DmlNikonButtonRecord *record, uint32_t state_word,
                         DmlMenuTrace *out);

#endif /* DML_NIKON_MENU_CONTRACT_H */
