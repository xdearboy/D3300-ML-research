#include <assert.h>
#include "../sim/keyboard.h"

int main(void) {
    assert(dml_sim_horizontal_key('a', 1) == DML_SIM_KEY_PREV_TAB);
    assert(dml_sim_horizontal_key('a', 0) == DML_SIM_KEY_NEXT_FOCUS);
    assert(dml_sim_horizontal_key('d', 1) == DML_SIM_KEY_NEXT_TAB);
    assert(dml_sim_horizontal_key('d', 0) == DML_SIM_KEY_NONE);
    assert(dml_sim_horizontal_key('h', 1) == DML_SIM_KEY_PREV_TAB);
    assert(dml_sim_horizontal_key('<', 1) == DML_SIM_KEY_PREV_TAB);
    assert(dml_sim_horizontal_key('l', 1) == DML_SIM_KEY_NEXT_TAB);
    assert(dml_sim_horizontal_key('>', 1) == DML_SIM_KEY_NEXT_TAB);
    assert(dml_sim_horizontal_key('\n', 1) == DML_SIM_KEY_NONE);
    return 0;
}
