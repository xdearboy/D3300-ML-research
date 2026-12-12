#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>

enum Pane { SHOOTING, INFO_DISPLAY, QUICK_SETTINGS, QUICK_OPTIONS, TABS, ITEMS, OPTIONS };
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

enum QuickItem { QUICK_ISO, QUICK_EV, QUICK_COUNT };

static const char *const iso_values[] = {"100", "200", "400", "800", "1600"};
static const char *const ev_values[] = {"-1.0", "-0.7", "-0.3", "0.0", "+0.3", "+0.7", "+1.0"};
enum { EV_ZERO = 3 };

static const struct {
    const char *label;
    const char *options;
    const char *const *values;
    int count;
} quick_items[QUICK_COUNT] = {
    [QUICK_ISO] = {"ISO sensitivity", "ISO options", iso_values, sizeof iso_values / sizeof *iso_values},
    [QUICK_EV] = {"Exposure compensation", "Exposure compensation options", ev_values, sizeof ev_values / sizeof *ev_values},
};

struct Menu {
    enum Pane pane;
    enum Tab tab;
    int item;
    int brightness;
    int pending;
    enum QuickItem quick_item;
    int quick_values[QUICK_COUNT];
    int pending_quick;
};

static int bounded(int value, int min, int max) {
    return value < min ? min : value > max ? max : value;
}

static bool apply(struct Menu *m, int key) {
    if (key == 'm' || key == 'x') {
        if (key == 'm' && (m->pane == SHOOTING || m->pane == INFO_DISPLAY ||
                           m->pane == QUICK_SETTINGS || m->pane == QUICK_OPTIONS)) {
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
            if (key != 'r') return false;
            m->pane = INFO_DISPLAY;
            return true;
        case INFO_DISPLAY:
            if (key == 'r') {
                m->pane = SHOOTING;
            } else if (key == 'i') {
                m->pane = QUICK_SETTINGS;
            } else {
                return false;
            }
            return true;
        case QUICK_SETTINGS:
            if (delta) {
                int next = bounded((int)m->quick_item + delta, 0, QUICK_COUNT - 1);
                if (next == (int)m->quick_item) return false;
                m->quick_item = (enum QuickItem)next;
            } else if (key == 'e') {
                m->pending_quick = m->quick_values[m->quick_item];
                m->pane = QUICK_OPTIONS;
            } else if (key == 'i') {
                m->pane = INFO_DISPLAY;
            } else {
                return false;
            }
            return true;
        case QUICK_OPTIONS:
            if (delta) {
                int last = quick_items[m->quick_item].count - 1;
                m->pending_quick = bounded(m->pending_quick + delta, 0, last);
            } else if (key == 'e' || key == 'a' || key == 'i') {
                if (key == 'e') m->quick_values[m->quick_item] = m->pending_quick;
                m->pane = QUICK_SETTINGS;
            } else {
                return false;
            }
            return true;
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
    enum QuickItem current = m->quick_item;
    const char *value = quick_items[current].values[m->quick_values[current]];
    switch (m->pane) {
        case SHOOTING:
            printf("Shooting | brightness %d\n", m->brightness);
            break;
        case INFO_DISPLAY:
            printf("INFO | ISO %s, EV %s\n",
                   iso_values[m->quick_values[QUICK_ISO]], ev_values[m->quick_values[QUICK_EV]]);
            break;
        case QUICK_SETTINGS:
            printf("Quick settings | > %s: %s\n", quick_items[current].label, value);
            break;
        case QUICK_OPTIONS:
            printf("%s | %s (saved: %s)\n", quick_items[current].options,
                   quick_items[current].values[m->pending_quick], value);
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
    struct Menu menu = {
        .pane = SHOOTING,
        .tab = SHOOTING_MENU,
        .quick_values = {[QUICK_EV] = EV_ZERO},
    };
    puts("D3300 stock menu preview (host only; no firmware)");
    puts("m MENU, r top INFO, i rear i, a/d left/right, w/s up/down, e OK, x half-press, q quit");
    show(&menu);
    for (int key; (key = getchar()) != EOF && key != 'q';) {
        if (apply(&menu, key)) show(&menu);
    }
    return ferror(stdin) || ferror(stdout) ? EXIT_FAILURE : EXIT_SUCCESS;
}
