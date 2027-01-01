/* Host side only. Draw a row through rough.framebuffer's instrument font.
 * Each input line specifies one glyph and a fractional top-left position. */
#include "subpixel/font.h"
#include "subpixel/path.h"
#include "subpixel_framebuffer.h"
#include <math.h>
#include <stdlib.h>

#define LINE(a,b,c,d) {1,{{a,b},{c,d}}}
static const cp_path_segment sharp[] = {
    LINE(1.65,.9,1.2,6.5), LINE(3.7,.5,3.25,6.1),
    LINE(.5,2.95,4.5,1.8), LINE(.5,5.2,4.5,4.05)
};
static const cp_path_segment flat[] = {
    LINE(1.25,.4,1.25,6.5), {3,{{1.25,3.65},{3.95,1.1},{5.5,4.2},{1.25,6.5}}}
};

/* These two musical signs have no scalar in the shared sensor alphabet. */
static int accidental(rough_framebuffer *target, unsigned code, unsigned scale,
                      double x, double y, uint32_t color) {
    const int left = (int)round(x), top = (int)round(y);
    const unsigned w = 5 * scale, h = 7 * scale;
    uint64_t storage[3 * 35 * 8 * 8] = {0};
    const unsigned n = w * h;
    cp_coverage_plane plane = {storage, n, w, w, h, left, top};
    cp_path_workspace work = {storage+n, storage+2*n, n};
    cp_path_options opts = {
        .transform = {scale, 0, 0, scale, x-.5, y-.5},
        .width = .58*scale, .tolerance = .01, .max_pixel_error = 2,
        .max_depth = 24, .max_patches = 100000, .max_sample_tests = 200000000,
        .strategy = CP_PATH_AUTO
    };
    cp_path_report report;
    int raised = code == 0x266f;
    return cp_path_rasterize(&plane, raised ? sharp : flat, raised ? 4 : 2,
                             &opts, &work, &report) == CP_PATH_OK &&
           rough_blend_subpixel_coverage(target, &plane, color, 1) == 0;
}

static int glyph(rough_framebuffer *target, unsigned code, unsigned scale,
                 double x, double y, unsigned gray) {
    if (!scale || scale > 8 || gray > 255 || !isfinite(x) || !isfinite(y) ||
        x < 0 || y < 0 || x+5*scale > target->width || y+7*scale > target->height)
        return 0;
    if (code == 0x266f || code == 0x266d)
        return accidental(target, code, scale, x, y, 0xff000000u | gray*0x010101);
    const unsigned left = (unsigned)round(x), top = (unsigned)round(y);
    uint8_t mask[35 * 8 * 8];
    if (!sf57_render_coverage(code, scale, x-left, y-top, mask, sizeof mask))
        return 0;
    for (unsigned j = 0; j < 7*scale; ++j) {
        uint32_t *dst = target->pixels + (top+j)*target->stride_pixels + left;
        for (unsigned i = 0; i < 5*scale; ++i) {
            const unsigned a = mask[j*5*scale + i];
            const unsigned sample = (a*gray + (255-a)*(dst[i]&255) + 127)/255;
            dst[i] = 0xff000000u | sample*0x010101;
        }
    }
    return 1;
}

int main(void) {
    unsigned width, height;
    if (scanf("%u%u", &width, &height) != 2 ||
        !width || width > 2048 || !height || height > 1024) return 1;
    uint32_t *pixels = malloc(width*height*sizeof *pixels);
    if (!pixels) return 1;
    rough_framebuffer target = {pixels, width, height, width, NULL, 0};
    for (unsigned i = 0; i < width*height; ++i) pixels[i] = 0xfffafafa;
    unsigned code, scale, gray;
    double x, y;
    int fields;
    while ((fields = scanf("%u%u%lf%lf%u", &code, &scale, &x, &y, &gray)) != EOF) {
        if (fields != 5) {
            fprintf(stderr, "Malformed glyph record\n");
            free(pixels);
            return 1;
        }
        if (!glyph(&target, code, scale, x, y, gray)) {
            fprintf(stderr, "Cannot render glyph U+%04x at (%g, %g)\n", code, x, y);
            free(pixels);
            return 1;
        }
    }
    printf("P5\n%u %u\n255\n", width, height);
    for (unsigned i = 0; i < width*height; ++i) putchar(pixels[i]&255);
    free(pixels);
    return ferror(stdin) || fflush(stdout) != 0;
}
