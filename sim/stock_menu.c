#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>

enum Pane { SHOOTING, TABS, ITEMS, OPTIONS };
enum Tab { PLAYBACK, SHOOTING_MENU, SETUP, RETOUCH, RECENT, TAB_COUNT };

static const char *const tabs[TAB_COUNT] = {
    "Playback", "Shooting", "Setup", "Retouch", "Recent settings",
};
static const char *const items[TAB_COUNT][2] = {
    {"Playback display options", "Image review"},
    {"Image quality", "Image size"},
    {"Monitor brightness", "Info display format"},
    {"D-Lighting", "Red-eye correction"},
    {NULL, NULL},
};

struct Menu {
    enum Pane pane;
    enum Tab tab;
    int item;
    int brightness;
    int pending;
};

static int bounded(int value, int min, int max) {
    return value < min ? min : value > max ? max : value;
}

static bool apply(struct Menu *m, int key) {
    if (key == 'm' || key == 'x') {
        if (m->pane == SHOOTING && key == 'm') {
            m->pane = items[m->tab][0] ? ITEMS : TABS;
        } else if (m->pane != SHOOTING) {
            m->pane = SHOOTING;
            m->pending = m->brightness;
        } else {
            return false;
        }
        return true;
    }

    const int delta = (key == 's') - (key == 'w');
    switch (m->pane) {
        case SHOOTING:
            return false;
        case TABS:
            if (delta) {
                int next = bounded((int)m->tab + delta, 0, TAB_COUNT - 1);
                if (next != (int)m->tab) m->item = 0;
                m->tab = (enum Tab)next;
            } else if (key == 'd' && items[m->tab][0]) {
                m->pane = ITEMS;
            } else {
                return false;
            }
            return true;
        case ITEMS:
            if (key == 'a') {
                m->pane = TABS;
            } else if (delta) {
                m->item = bounded(m->item + delta, 0, 1);
            } else if ((key == 'd' || key == 'e') && m->tab == SETUP && m->item == 0) {
                m->pending = m->brightness;
                m->pane = OPTIONS;
            } else {
                return false;
            }
            return true;
        case OPTIONS:
            if (key == 'a') {
                m->pending = m->brightness;
                m->pane = ITEMS;
            } else if (delta) {
                m->pending = bounded(m->pending - delta, -5, 5);
            } else if (key == 'e') {
                m->brightness = m->pending;
                m->pane = ITEMS;
            } else {
                return false;
            }
            return true;
    }
    return false;
}

static void show(const struct Menu *m) {
    switch (m->pane) {
        case SHOOTING:
            printf("Shooting | brightness %d\n", m->brightness);
            break;
        case TABS:
            printf("Tabs | %s\n", tabs[m->tab]);
            break;
        case ITEMS:
            printf("Items | %s > %s\n", tabs[m->tab], items[m->tab][m->item]);
            break;
        case OPTIONS:
            printf("Options | Monitor brightness: %d (saved: %d)\n", m->pending, m->brightness);
            break;
    }
    fflush(stdout);
}

int main(void) {
    struct Menu menu = { .pane = SHOOTING, .tab = SHOOTING_MENU };
    puts("D3300 stock menu preview (host only; no firmware)");
    puts("m MENU, a/d left/right, w/s up/down, e OK, x half-press, q quit");
    show(&menu);
    for (int key; (key = getchar()) != EOF && key != 'q';) {
        if (apply(&menu, key)) show(&menu);
    }
    return ferror(stdin) || ferror(stdout) ? EXIT_FAILURE : EXIT_SUCCESS;
}
