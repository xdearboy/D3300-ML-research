#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../modules/fuji_film_sim.h"

static unsigned lut_u8(uint16_t value) {
    return (unsigned)((value + UINT32_C(128)) / UINT32_C(257));
}

static int finish_output(void) {
    return fflush(stdout) == EOF || ferror(stdout) ? EXIT_FAILURE : EXIT_SUCCESS;
}

static void draw_ramp(unsigned y, const uint16_t *lut) {
    printf("<g id=\"%s\" shape-rendering=\"crispEdges\">\n", lut ? "curve" : "linear");
    for (unsigned x = 0; x < 256; ++x) {
        unsigned v = lut ? lut_u8(lut[x]) : x;
        printf("<rect x=\"%u\" y=\"%u\" width=\"2\" height=\"38\" fill=\"#%02x%02x%02x\"/>\n",
               32 + 2 * x, y, v, v, v);
    }
    puts("</g>");
}

int main(int argc, char **argv) {
    const DmlFujiProfile *profile = dml_fuji_get_profile(DML_FUJI_CLASSIC_CHROME);
    if (!profile) return EXIT_FAILURE;
    if (argc == 2 && strcmp(argv[1], "--lut-u8") == 0) {
        for (unsigned x = 0; x < 256; ++x) {
            printf("%u\n", lut_u8(profile->lut[x]));
        }
        return finish_output();
    }
    if (argc != 1) {
        fprintf(stderr, "usage: %s [--lut-u8]\n", argv[0]);
        return EXIT_FAILURE;
    }

    puts("<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"576\" height=\"206\">"
         "<title>Project Classic Chrome curve on a grayscale ramp</title>"
         "<rect width=\"576\" height=\"206\" fill=\"#10151c\"/>"
         "<g fill=\"#ecf0f3\" font-family=\"sans-serif\">"
         "<text x=\"32\" y=\"32\" font-size=\"20\">Classic Chrome tone curve</text>"
         "<text x=\"32\" y=\"57\" font-size=\"13\">Input / linear grayscale</text>"
         "<text x=\"32\" y=\"124\" font-size=\"13\">Output / project LUT</text>"
         "<text x=\"32\" y=\"192\" font-size=\"11\">Synthetic host preview, not camera output</text>"
         "</g>");
    draw_ramp(63, NULL);
    draw_ramp(130, profile->lut);
    puts("</svg>");
    return finish_output();
}
