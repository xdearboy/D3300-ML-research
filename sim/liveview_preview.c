/* Offline Netpbm frame in, rendered Netpbm preview out. No device I/O. */
#include "../modules/photo_assist.h"

#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { FRAME_LIMIT = 4096, HUD_W = 132, HUD_H = 60 };

static int header_number(FILE *in, unsigned limit, unsigned *out) {
    int c;
    do {
        c = fgetc(in);
        if (c == '#') {
            do {
                c = fgetc(in);
            } while (c != EOF && c != '\n' && c != '\r');
        }
    } while (c != EOF && isspace(c));
    if (c < '0' || c > '9') return 0;

    unsigned number = 0;
    do {
        if (number > limit / 10u) return 0;
        number = number * 10u + (unsigned)(c - '0');
        if (number > limit) return 0;
        c = fgetc(in);
    } while (c >= '0' && c <= '9');
    if (c == EOF || !isspace(c) || number == 0) return 0;
    *out = number;
    return 1;
}

static int read_pgm_header(FILE *in, unsigned *width, unsigned *height) {
    if (fgetc(in) != 'P' || fgetc(in) != '5') return 0;
    int space = fgetc(in);
    if (space == EOF || !isspace(space)) return 0;
    unsigned maxval;
    return header_number(in, FRAME_LIMIT, width) &&
           header_number(in, FRAME_LIMIT, height) &&
           header_number(in, 255, &maxval) && maxval == 255;
}

static int write_ppm(FILE *out, const DmlDrawBufferEntry *entry) {
    unsigned char rgb[3 * FRAME_LIMIT];
    const size_t stride = entry->stride / sizeof(*entry->pixels);
    const size_t row_size = (size_t)entry->width * 3u;
    if (fprintf(out, "P6\n%u %u\n255\n", (unsigned)entry->width, (unsigned)entry->height) < 0)
        return 0;
    for (unsigned y = 0; y < entry->height; ++y) {
        const uint32_t *row = entry->pixels + (size_t)y * stride;
        for (unsigned x = 0; x < entry->width; ++x) {
            uint32_t pixel = row[x];
            rgb[3 * x] = (unsigned char)(pixel >> 16);
            rgb[3 * x + 1] = (unsigned char)(pixel >> 8);
            rgb[3 * x + 2] = (unsigned char)pixel;
        }
        if (fwrite(rgb, 1, row_size, out) != row_size) return 0;
    }
    return fflush(out) == 0;
}

int main(int argc, char **argv) {
    const int plain = argc == 2 && strcmp(argv[1], "--no-overlays") == 0;
    if (argc != 1 && !plain) {
        fputs("Usage: d3300_liveview_preview [--no-overlays] < frame.pgm > preview.ppm\n", stderr);
        return 2;
    }
    unsigned width, height;
    if (!read_pgm_header(stdin, &width, &height)) {
        fputs("Expected one binary P5 PGM frame, maxval 255 and dimensions up to 4096x4096\n", stderr);
        return 1;
    }
    const size_t size = (size_t)width * height;
    uint8_t *luma = malloc(size);
    if (!luma) {
        fputs("Cannot allocate the luma frame\n", stderr);
        return 1;
    }
    if (fread(luma, 1, size, stdin) != size || fgetc(stdin) != EOF || ferror(stdin)) {
        fputs("PGM raster size does not match the header\n", stderr);
        free(luma);
        return 1;
    }

    DmlDrawBufferTable table;
    dml_draw_buffer_init(&table);
    const int index = dml_draw_buffer_create(&table, (uint16_t)width, (uint16_t)height);
    if (index < 0) {
        fputs("Cannot allocate the preview buffer\n", stderr);
        free(luma);
        return 1;
    }
    DmlDrawBufferEntry *entry = &table.entries[index];
    const size_t stride = entry->stride / sizeof(*entry->pixels);
    for (unsigned y = 0; y < height; ++y) {
        uint32_t *row = entry->pixels + (size_t)y * stride;
        for (unsigned x = 0; x < width; ++x)
            row[x] = 0xff000000u | ((uint32_t)luma[(size_t)y * width + x] * 0x010101u);
    }

    if (!plain) {
        dml_photo_assist_apply_zebra(&table, index, luma, (int)width, (int)height, DML_ZEBRA_95, 0);
        dml_photo_assist_apply_peaking(&table, index, luma, (int)width, (int)height, DML_PEAK_GREEN, DML_PEAK_SENS_MED);
        if (width >= HUD_W + 8u && height >= HUD_H + 8u)
            dml_photo_assist_draw_histogram(&table, index, luma, (int)width, (int)height,
                                          (int)width - HUD_W - 8, (int)height - HUD_H - 8, DML_HISTO_LUMA);
    }

    const int success = write_ppm(stdout, entry);
    dml_draw_buffer_cleanup(&table);
    free(luma);
    if (!success) fputs("Cannot write the PPM preview\n", stderr);
    return success ? 0 : 1;
}
