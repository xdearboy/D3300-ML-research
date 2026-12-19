// Host-only OpenVG API example. The glyph grid is original, not camera data.
#include <EGL/egl.h>
#include <VG/openvg.h>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

#include "d3300_open_sans.inc"

constexpr int W = 480, H = 40, SCALE = 4;
constexpr char TEXT[] = "D3VO.RU";
constexpr int N = sizeof(TEXT) - 1;
constexpr int LEFT = (W - (N * 6 - 1) * SCALE) / 2;
constexpr int TOP = (H - 7 * SCALE) / 2;
constexpr unsigned char GLYPHS[N][7] = {
    {30, 17, 17, 17, 17, 17, 30}, // D
    {30, 1, 1, 14, 1, 1, 30},     // 3
    {17, 17, 17, 17, 17, 10, 4},  // V
    {14, 17, 17, 17, 17, 17, 14}, // O
    {0, 0, 0, 0, 0, 12, 12},     // .
    {30, 17, 17, 30, 20, 18, 17}, // R
    {17, 17, 17, 17, 17, 17, 14}, // U
};

void check(bool ok, const char* stage) {
    if (!ok) {
        std::fprintf(stderr, "%s failed (EGL=0x%x)\n", stage, eglGetError());
        std::exit(1);
    }
}

void vg_check(const char* stage) {
    const VGErrorCode err = vgGetError();
    if (err != VG_NO_ERROR) {
        std::fprintf(stderr, "%s failed (VG=0x%x)\n", stage, err);
        std::exit(1);
    }
}

void draw_caption(std::vector<bool>& expected_ink) {
    std::vector<VGubyte> segments;
    std::vector<VGfloat> coordinates;
    for (int glyph = 0; glyph < N; ++glyph) {
        for (int row = 0; row < 7; ++row) {
            for (int col = 0; col < 5; ++col) {
                if (!(GLYPHS[glyph][row] & (16u >> col)))
                    continue;
                const int ix = LEFT + (glyph * 6 + col) * SCALE;
                const int iy = H - TOP - (row + 1) * SCALE;
                const VGfloat x = ix, y = iy, size = SCALE;
                const VGubyte contour[] = {VG_MOVE_TO_ABS, VG_LINE_TO_ABS,
                    VG_LINE_TO_ABS, VG_LINE_TO_ABS, VG_CLOSE_PATH};
                const VGfloat corners[] = {x, y, x + size, y, x + size, y + size, x, y + size};
                segments.insert(segments.end(), contour, contour + 5);
                coordinates.insert(coordinates.end(), corners, corners + 8);
                for (int dy = 0; dy < SCALE; ++dy)
                    for (int dx = 0; dx < SCALE; ++dx)
                        expected_ink[(iy + dy) * W + ix + dx] = true;
            }
        }
    }
    const VGPath path = vgCreatePath(VG_PATH_FORMAT_STANDARD, VG_PATH_DATATYPE_F,
        1, 0, 0, 0, VG_PATH_CAPABILITY_APPEND_TO);
    const VGPaint paint = vgCreatePaint();
    vg_check("create path and paint");
    vgAppendPathData(path, static_cast<VGint>(segments.size()), segments.data(), coordinates.data());
    const VGfloat ink[] = {0.80f, 0.94f, 0.96f, 1.0f};
    vgSetParameterfv(paint, VG_PAINT_COLOR, 4, ink);
    vgSetPaint(paint, VG_FILL_PATH);
    vgDrawPath(path, VG_FILL_PATH);
    vgDestroyPath(path);
    vgDestroyPaint(paint);
    vg_check("draw path");
}

void draw_open_sans_caption() {
    // Scale in font units and center the ink bounds, not the advance box.
    constexpr float scale = 0.016f;
    std::vector<VGfloat> coordinates;
    for (unsigned i = 0; i < sizeof(FONT_COORDINATES) / sizeof(VGfloat); i += 2) {
        coordinates.push_back(W / 2.0f + (FONT_COORDINATES[i] - FONT_CENTER_X2 / 2.0f) * scale);
        coordinates.push_back(H / 2.0f + (FONT_COORDINATES[i + 1] - FONT_CENTER_Y2 / 2.0f) * scale);
    }
    const VGPath path = vgCreatePath(VG_PATH_FORMAT_STANDARD, VG_PATH_DATATYPE_F,
        1, 0, 0, 0, VG_PATH_CAPABILITY_APPEND_TO);
    const VGPaint paint = vgCreatePaint();
    vg_check("create Open Sans path and paint");
    vgAppendPathData(path, sizeof(FONT_SEGMENTS), FONT_SEGMENTS, coordinates.data());
    const VGfloat ink[] = {19 / 255.0f, 42 / 255.0f, 53 / 255.0f, 1};
    vgSeti(VG_FILL_RULE, VG_NON_ZERO);
    vgSetParameterfv(paint, VG_PAINT_COLOR, 4, ink);
    vgSetPaint(paint, VG_FILL_PATH);
    vgDrawPath(path, VG_FILL_PATH);
    vgDestroyPath(path);
    vgDestroyPaint(paint);
    vg_check("draw Open Sans paths");
}

int main(int argc, char** argv) {
    const bool blank = argc == 2 && std::strcmp(argv[1], "--blank") == 0;
    const bool trace = argc == 2 && std::strcmp(argv[1], "--egl-trace") == 0;
    const bool open_sans = argc == 2 && std::strcmp(argv[1], "--open-sans-info") == 0;
    if (argc != 1 && !blank && !trace && !open_sans) {
        std::fprintf(stderr, "usage: %s [--blank | --egl-trace | --open-sans-info]\n", argv[0]);
        return 2;
    }
    EGLDisplay display = eglGetDisplay(EGL_DEFAULT_DISPLAY);
    check(display != EGL_NO_DISPLAY, "eglGetDisplay");
    EGLint major = 0, minor = 0;
    check(eglInitialize(display, &major, &minor), "eglInitialize");
    check(eglBindAPI(EGL_OPENVG_API), "eglBindAPI");
    // Recorded result, not a reconstruction of the stock 17-word attribute array.
    const EGLint requested_buffers = trace ? 1 : 0;
    const EGLint requested_samples = trace ? 4 : 0;
    const EGLint wanted[] = {EGL_SURFACE_TYPE, EGL_PBUFFER_BIT,
        EGL_RENDERABLE_TYPE, EGL_OPENVG_BIT, EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8,
        EGL_BLUE_SIZE, 8, EGL_ALPHA_SIZE, 8, EGL_SAMPLE_BUFFERS, requested_buffers,
        EGL_SAMPLES, requested_samples, EGL_NONE};
    EGLConfig config = nullptr;
    EGLint count = 0, samples = -1, sample_buffers = -1, config_id = -1;
    check(eglChooseConfig(display, wanted, &config, 1, &count) && count == 1, "eglChooseConfig");
    check(eglGetConfigAttrib(display, config, EGL_SAMPLES, &samples)
          && samples == requested_samples, "exact config sample count");
    check(eglGetConfigAttrib(display, config, EGL_SAMPLE_BUFFERS, &sample_buffers)
          && sample_buffers == requested_buffers, "exact config sample buffers");
    check(eglGetConfigAttrib(display, config, EGL_CONFIG_ID, &config_id), "config ID");

    const EGLint bootstrap_attributes[] = {EGL_WIDTH, 1, EGL_HEIGHT, 1, EGL_NONE};
    EGLSurface bootstrap = eglCreatePbufferSurface(display, config, bootstrap_attributes);
    check(bootstrap != EGL_NO_SURFACE, "eglCreatePbufferSurface");
    EGLContext context = eglCreateContext(display, config, EGL_NO_CONTEXT, nullptr);
    check(context != EGL_NO_CONTEXT, "eglCreateContext");
    check(eglMakeCurrent(display, bootstrap, bootstrap, context), "eglMakeCurrent bootstrap");

    VGImage image = vgCreateImage(VG_sRGBA_8888, W, H, VG_IMAGE_QUALITY_NONANTIALIASED);
    vg_check("vgCreateImage");
    const auto client_image = reinterpret_cast<EGLClientBuffer>(static_cast<std::uintptr_t>(image));
    EGLint null_image_error = EGL_SUCCESS, invalid_config_error = EGL_SUCCESS;
    // The guard fill is from the published lens-draw probe, not camera pixels.
    if (trace) {
        const EGLSurface missing = eglCreatePbufferFromClientBuffer(
            display, EGL_OPENVG_IMAGE, nullptr, config, nullptr);
        null_image_error = eglGetError();
        check(missing == EGL_NO_SURFACE && null_image_error == EGL_BAD_PARAMETER,
              "recorded null image control");
        const EGLSurface bad_config = eglCreatePbufferFromClientBuffer(
            display, EGL_OPENVG_IMAGE, client_image, nullptr, nullptr);
        invalid_config_error = eglGetError();
        check(bad_config == EGL_NO_SURFACE && invalid_config_error == EGL_BAD_CONFIG,
              "recorded invalid config control");
        const std::vector<VGuint> guard(W * H, 0xA5A5A5A5u);
        vgImageSubData(image, guard.data(), W * 4, VG_sRGBA_8888, 0, 0, W, H);
        vg_check("preload published guard value into RI image");
    }
    EGLSurface target = eglCreatePbufferFromClientBuffer(display, EGL_OPENVG_IMAGE,
        client_image, config, nullptr);
    check(target != EGL_NO_SURFACE, "eglCreatePbufferFromClientBuffer");
    check(eglMakeCurrent(display, target, target, context), "eglMakeCurrent image pbuffer");
    const char* renderer = reinterpret_cast<const char*>(vgGetString(VG_RENDERER));
    check(renderer != nullptr, "vgGetString(VG_RENDERER)");

    std::vector<bool> expected_ink(W * H);
    if (!trace) {
        const VGfloat background[] = {0.05f, 0.14f, 0.20f, 1.0f};
        const VGfloat info_background[] = {156 / 255.0f, 221 / 255.0f, 230 / 255.0f, 1};
        vgSetfv(VG_CLEAR_COLOR, 4, open_sans ? info_background : background);
        vgSeti(VG_RENDERING_QUALITY, open_sans ? VG_RENDERING_QUALITY_BETTER
                                             : VG_RENDERING_QUALITY_NONANTIALIASED);
        vgClear(0, 0, W, H);
        if (open_sans)
            draw_open_sans_caption();
        else if (!blank)
            draw_caption(expected_ink);
        vgFinish();
        vg_check("clear/draw/finish");
    }

    std::vector<VGuint> from_surface(W * H, 0), from_image(W * H, 1);
    vgReadPixels(from_surface.data(), W * 4, VG_sRGBA_8888, 0, 0, W, H);
    vg_check("vgReadPixels");
    check(eglMakeCurrent(display, bootstrap, bootstrap, context), "detach target");
    check(eglDestroySurface(display, target), "destroy image pbuffer");
    vgGetImageSubData(image, from_image.data(), W * 4, VG_sRGBA_8888, 0, 0, W, H);
    vg_check("vgGetImageSubData");
    check(from_surface == from_image, "surface and source-image RGBA equality");
    if (trace) {
        for (const VGuint word : from_image)
            check(word == 0xA5A5A5A5u, "known guard survives pbuffer setup and both readbacks");
    } else if (open_sans) {
        unsigned changed = 0;
        for (int y = 0; y < H; ++y) {
            for (int x = 0; x < W; ++x) {
                if (from_image[y * W + x] == from_image[0])
                    continue;
                check(x > 0 && x < W - 1 && y > 0 && y < H - 1, "centered caption is not clipped");
                ++changed;
            }
        }
        check(changed > 0, "Open Sans contour ink is visible");
        std::fprintf(stderr, "Open Sans Semibold; %dx%d; both RGBA readbacks match, ink=%u\n",
                     W, H, changed);
    } else {
        const VGuint bg = from_image[0];
        VGuint first_ink = bg;
        int ink_count = 0;
        for (int i = 0; i < W * H; ++i) {
            const VGuint pixel = from_image[i];
            check((pixel != bg) == expected_ink[i], "readback matches the original path geometry");
            if (pixel != bg) {
                if (ink_count == 0)
                    first_ink = pixel;
                check(pixel == first_ink, "uniform ink color");
                ++ink_count;
            }
        }
        check(blank ? ink_count == 0 : ink_count > 0, "ink delta versus blank");
        std::fprintf(stderr, "OpenVG renderer=%s; EGL=%d.%d; %dx%d; both RGBA readbacks match, ink=%d\n",
                     renderer, major, minor, W, H, ink_count);
    }

    vgDestroyImage(image);
    vg_check("vgDestroyImage");
    check(eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT), "unbind context");
    check(eglDestroyContext(display, context), "destroy context");
    check(eglDestroySurface(display, bootstrap), "destroy bootstrap");
    check(eglTerminate(display), "eglTerminate");

    if (trace) {
        std::printf("{\n  \"mode\": \"recorded_egl_subset_on_software_ri\",\n"
                    "  \"reference_egl\": \"%d.%d\", \"reference_config_id\": %d,\n"
                    "  \"config_sample_buffers\": %d, \"config_samples\": %d,\n"
                    "  \"reference_image_surface_samples\": 1,\n"
                    "  \"null_image_error\": \"0x%04X\", \"invalid_config_error\": \"0x%04X\",\n"
                    "  \"guard_readback_bytes_matched\": %d, \"caption_replayed\": false,\n"
                    "  \"native_pbuffer_return_proven\": false\n}\n",
                    major, minor, config_id, sample_buffers, samples,
                    static_cast<unsigned>(null_image_error),
                    static_cast<unsigned>(invalid_config_error), W * H * 4);
        return std::fflush(stdout) == 0 ? 0 : 1;
    }
    std::printf("P6\n%d %d\n255\n", W, H);
    for (int y = H - 1; y >= 0; --y) {
        for (int x = 0; x < W; ++x) {
            const VGuint p = from_image[y * W + x];
            std::putchar((p >> 24) & 255);
            std::putchar((p >> 16) & 255);
            std::putchar((p >> 8) & 255);
        }
    }
    return std::fflush(stdout) == 0 ? 0 : 1;
}
