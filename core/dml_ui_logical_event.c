#include "dml_ui_logical_event.h"

/* C 1.02 CMENUTopMenuView. Each nonzero row is a table-selected
 * virtual method, not a physical key. PCs have the Thumb bit cleared.
 * tests/test_menu_routes.py checks both catalogues against disassembly. */
static const DmlUiLogicalRoute routes_44[29] = {
    [1] = { 1u, 0x12Cu, 0x90076FF4u },
    [2] = { 2u, 0x128u, 0x90076E70u },
    [3] = { 3u, 0x120u, 0x90076E6Cu },
    [4] = { 4u, 0x124u, 0x90076E6Eu },
    [5] = { 5u, 0x130u, 0x90077512u },
    [6] = { 6u, 0x134u, 0x90077540u },
    [7] = { 7u, 0x138u, 0x90077548u },
    [8] = { 8u, 0x13Cu, 0x90077550u },
    [9] = { 9u, 0x140u, 0x900776ECu },
    [10] = { 10u, 0x144u, 0x900776EEu },
    [11] = { 11u, 0x148u, 0x900776F0u },
    [12] = { 12u, 0x14Cu, 0x900777DEu },
    [13] = { 13u, 0x150u, 0x9007786Au },
    [14] = { 14u, 0x154u, 0x90255992u },
    [15] = { 15u, 0x158u, 0x900777E2u },
    [16] = { 16u, 0x15Cu, 0x900777E6u },
    [17] = { 17u, 0x160u, 0x90077892u },
    [18] = { 18u, 0x164u, 0x900778BAu },
    [19] = { 19u, 0x168u, 0x9007796Eu },
    [20] = { 20u, 0x16Cu, 0x90077866u },
    [21] = { 21u, 0x170u, 0x90077C7Eu },
    [22] = { 22u, 0x184u, 0x90077CF0u },
    [25] = { 25u, 0x174u, 0x9007774Eu },
    [26] = { 26u, 0x178u, 0x90077796u },
    [27] = { 27u, 0x17Cu, 0x90077CBCu },
    [28] = { 28u, 0x180u, 0x90255AE6u },
};

static const DmlUiLogicalRoute routes_48[29] = {
    [1] = { 1u, 0x194u, 0x90255B26u },
    [2] = { 2u, 0x190u, 0x90255B24u },
    [3] = { 3u, 0x188u, 0x90255B20u },
    [4] = { 4u, 0x18Cu, 0x90255B22u },
    [5] = { 5u, 0x198u, 0x90255B28u },
    [6] = { 6u, 0x19Cu, 0x90255B2Au },
    [7] = { 7u, 0x1A0u, 0x90255B2Cu },
    [8] = { 8u, 0x1A4u, 0x90255B2Eu },
    [9] = { 9u, 0x1A8u, 0x90255B30u },
    [10] = { 10u, 0x1ACu, 0x90255B32u },
    [11] = { 11u, 0x1B0u, 0x90255B34u },
    [12] = { 12u, 0x1B4u, 0x90255B36u },
    [13] = { 13u, 0x1B8u, 0x90255B38u },
    [14] = { 14u, 0x1BCu, 0x90255B3Au },
    [15] = { 15u, 0x1C0u, 0x90255B3Cu },
    [16] = { 16u, 0x1C4u, 0x90255B3Eu },
    [17] = { 17u, 0x1C8u, 0x90255B5Eu },
    [18] = { 18u, 0x1CCu, 0x90255B60u },
    [19] = { 19u, 0x1D0u, 0x90255B62u },
    [20] = { 20u, 0x1D4u, 0x90255B64u },
    [21] = { 21u, 0x1D8u, 0x90255B66u },
    [25] = { 25u, 0x1DCu, 0x90255B68u },
    [26] = { 26u, 0x1E0u, 0x90255B6Au },
    [27] = { 27u, 0x1E4u, 0x90255B6Cu },
    [28] = { 28u, 0x1E8u, 0x90255B6Eu },
};

int dml_ui_table_lookup(uint16_t view_slot, uint8_t logical_id, DmlUiLogicalRoute *out_route) {
    if (!out_route || logical_id >= 29u || (view_slot != 0x44u && view_slot != 0x48u)) {
        return 0;
    }
    const DmlUiLogicalRoute *table = view_slot == 0x44u ? routes_44 : routes_48;
    if (!table[logical_id].rom_target) {
        return 0;
    }
    *out_route = table[logical_id];
    return 1;
}

int dml_ui_logical_route_lookup(uint8_t logical_id, DmlUiLogicalRoute *out_route) {
    return dml_ui_table_lookup(0x44u, logical_id, out_route);
}
