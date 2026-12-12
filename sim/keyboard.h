#ifndef DML_SIM_KEYBOARD_H
#define DML_SIM_KEYBOARD_H

/* Terminal keyboard shortcuts, not Nikon button codes. */
typedef enum {
    DML_SIM_KEY_NONE,
    DML_SIM_KEY_PREV_TAB,
    DML_SIM_KEY_NEXT_TAB,
    DML_SIM_KEY_NEXT_FOCUS,
} DmlSimHorizontalKey;

static inline DmlSimHorizontalKey dml_sim_horizontal_key(int key, int menu_visible) {
    if (!menu_visible) {
        return key == 'a' ? DML_SIM_KEY_NEXT_FOCUS : DML_SIM_KEY_NONE;
    }
    switch (key) {
        case 'a':
        case 'h':
        case '<':
            return DML_SIM_KEY_PREV_TAB;
        case 'd':
        case 'l':
        case '>':
            return DML_SIM_KEY_NEXT_TAB;
        default:
            return DML_SIM_KEY_NONE;
    }
}

#endif
