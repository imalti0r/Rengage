// Game resolution: the size the game composes its frame in (its output: canvas, UI and swapchain) and the size of its
// 3D scene, above the shipped 1920x1080 and 1600x900. The game does the rendering itself, as with the community
// resolution mods (UltraCam, Visual Fixes): the patch sets output and scene (recomp/patches-v121.txt,
// patches-v143.txt; MacNativeGames games/totk/runtime/game_patches.c and game_patches_v143.c, MIT, Copyright (c) 2026
// MacNativeGames contributors) make the game read both sizes from the patch page, and the texture heap that holds the
// output- and scene-sized render targets grows with them.
//
// Settings, read at start: TOTK_OUTPUT_RES = <w>x<h> (default 1920x1080, the game's own), TOTK_RENDER_SCALE = the
// scene's size relative to the output: "game" (default, 5/6, the game's 1600x900 at 1080p) or a percentage; above 100
// the game supersamples its scene, which smooths edges (anti-aliasing) at the cost of GPU time. The game's own final
// pass (FSR 1 EASU) scales the scene to the output; the present scales the output to the window (vk_fsr.c).
//
// Patch page: +16 the scene size {w, h} as floats, +32 the output size and +48 the swapchain size as {w, h} in one
// 64-bit word, +40 the renderer (1.2.1) or display configuration (1.4.3) the patched code stores there.
// +56 the camera's aspect ratio as a float when the output is not 16:9 (set aspect), +60 the field-of-view factor
// (set fov, res_fov_live).
// 1.4.3 scales the scene it reads by output width / 1920 (a 2560x1440 output renders its 1600x900 scene at 2128x1200;
// MacNativeGames measured the same), so its page holds the wanted size divided by that factor and the game's 5/6 needs
// no scene patch. 1.2.1 renders the size it reads (1600x900 on a 2560x1440 output): its page holds the wanted size, and
// the scene set is on whenever the output differs from 1920x1080.
//
// Heap: agl's DynamicTextureAllocator is one fixed heap, "DynamicTextureAllocatorMem" in
// System/HeapSize/Product.Nin_NX_NVN.HeapDef.byml.zs (113664 KiB, carved from "Graphics", 201728 KiB). At 2560x1440
// the shipped size runs out at the title screen. Both heaps grow by the same amount: the shipped size times the output's
// pixel ratio above 1920x1080 plus the scene's above 1600x900 (MacNativeGames' measurement: a 3440x1440 canvas with a
// 4620x1935 scene crashed at +258 MiB and loaded at +400 MiB; this formula gives +750 MiB there). romfs.c serves the
// rewritten table (res_heapdef_build) in place of the original; memory.c adds the amount to the application pool, so
// no other heap shrinks. Without the rewritten table (a RomFS that lacks it, a format this code does not know) the
// patch sets stay off and the game keeps its own sizes.
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <zstd.h>

#include "cfg.h"
#include "gfx.h"
#include "host.h"
#include "ov.h"
// runtime/ui/menu.cpp: the monitor the window is on, for capping the game resolution (0 when unknown)
int gfx_window_monitor_size(int *w, int *h);

#define BASE_W 1920
#define BASE_H 1080
#define SCENE_W 1600
#define SCENE_H 900
#define DTA_KIB 113664u      // DynamicTextureAllocatorMem, shipped
#define SCENE_MAX 4096       // per side, as MacNativeGames' TOTK_RENDER_RES

static struct {
    int decided;
    unsigned ow, oh, sw, sh;   // output and scene
    int scene_set;             // the scene differs from the game's 5/6 of the output
    int heapdef_ok;            // romfs.c serves the grown HeapDef
    int on;                    // res_init switched the patch sets on
} R;

// The window's size (TOTK_WINDOW_SIZE), or the monitor's when that is not readable. The game resolution is kept
// at or below it: a larger picture would be scaled back down on its way to the screen, throwing away what DLSS
// just upscaled, so every DLSS mode would look the same. 0 when neither is known.
static void window_cap(int *cw, int *ch) {
    unsigned w = 0, h = 0;
    char tail;
    *cw = *ch = 0;
    if (sscanf(cfg_value("TOTK_WINDOW_SIZE"), "%ux%u%c", &w, &h, &tail) == 2 && w >= 320 && h >= 240) {
        *cw = (int)w, *ch = (int)h;
        return;
    }
    gfx_window_monitor_size(cw, ch);
}

// The largest 16:9-preserving size at or below w x h, even dimensions.
static void fit_into(unsigned *w, unsigned *h, int cw, int ch) {
    if (cw <= 0 || ch <= 0 || ((int64_t)*w <= cw && (int64_t)*h <= ch)) return;
    double f = fmin((double)cw / *w, (double)ch / *h);
    unsigned nw = (unsigned)(*w * f) & ~1u, nh = (unsigned)(*h * f) & ~1u;
    if (nw >= 1280 && nh >= 720) {
        rt_log("resolution: %ux%u is larger than the %dx%d window; %ux%u", *w, *h, cw, ch, nw, nh);
        *w = nw, *h = nh;
    }
}

static void decide(void) {
    if (R.decided) return;
    R.decided = 1;
    R.ow = BASE_W;
    R.oh = BASE_H;
    const char *o = cfg_value("TOTK_OUTPUT_RES");
    unsigned w = 0, h = 0;
    char tail;
    if (sscanf(o, "%ux%u%c", &w, &h, &tail) == 2 && w >= 1280 && h >= 720 && w <= 7680 && h <= 4320) {
        int cw, ch;
        window_cap(&cw, &ch);
        fit_into(&w, &h, cw, ch);
        R.ow = w & ~1u;
        R.oh = h & ~1u;
    } else {
        rt_log("resolution: TOTK_OUTPUT_RES=%s is not <width>x<height> in 1280x720..7680x4320; 1920x1080", o);
    }
    const char *s = cfg_value("TOTK_RENDER_SCALE");
    double k = 5.0 / 6.0;
    if (strcmp(s, "game")) {
        char *end;
        double pct = strtod(s, &end);
        if (end != s && !*end && pct >= 25 && pct <= 400) {
            k = pct / 100.0;
            R.scene_set = 1;
        } else {
            rt_log("resolution: TOTK_RENDER_SCALE=%s is not game or a percentage 25..400; game", s);
        }
    }
    double sw = R.ow * k, sh = R.oh * k;
    double fit = fmin(1.0, fmin(SCENE_MAX / sw, SCENE_MAX / sh));
    if (fit < 1.0) R.scene_set = 1;
    R.sw = (unsigned)(sw * fit + 0.5);
    R.sh = (unsigned)(sh * fit + 0.5);
}

static int bigger(void) {
    decide();
    return R.ow != BASE_W || R.oh != BASE_H || R.scene_set;
}

// What the settings tell Engage to draw, in the sizes the game takes: the six 16:9 sizes plus the 21:9 and 32:9
// monitor sizes (runtime/ui/menu.cpp row_window_size and engage_setup/launcher.py offer the same ones). 0 a size as
// given, 1 a window that is not one of them (the largest one that fits inside it), -1 TOTK_WINDOW_SIZE is not
// <width>x<height> at all (the game's own 1920x1080). engage_apply logs the last two; engage_heap_extra_kib takes
// whatever came out as the session's draw size. Both read the same setting, so the guest pool always covers what the
// game was told to draw.
static float dlss_shrink(void);   // defined below engage_apply's helpers; the pool sizing runs before it
static int engage_window_size(unsigned *w, unsigned *h) {
    *w = BASE_W, *h = BASE_H;
    unsigned wn = 0, hn = 0;
    char tail;
    if (sscanf(cfg_value("TOTK_WINDOW_SIZE"), "%ux%u%c", &wn, &hn, &tail) != 2 || wn < 1280 || hn < 720) return -1;
    // 1366x768 is in the menu's list for TotK and not here: Engage only drew the six 16:9 sizes before the ultrawide
    // ones, and the menu skips it for Engage so every size the row offers is one the game draws.
    static const unsigned kOk[][2] = {{1280, 720}, {1600, 900}, {1920, 1080}, {2560, 1440}, {3200, 1800}, {3840, 2160},
                                      {2560, 1080}, {3440, 1440}, {3840, 1600}, {5120, 2160}, {3840, 1080}, {5120, 1440}};
    unsigned pw = 0, ph = 0;
    for (size_t i = 0; i < sizeof kOk / sizeof *kOk; i++) {
        if (kOk[i][0] == wn && kOk[i][1] == hn) { pw = wn, ph = hn; break; }
        // The largest listed size that fits inside the window: mixing 16:9 and ultrawide shapes means list order
        // no longer decides which of two fitting sizes is bigger (a 3840x1600 window also fits 3840x1080).
        if (kOk[i][0] <= wn && kOk[i][1] <= hn && (uint64_t)kOk[i][0] * kOk[i][1] > (uint64_t)pw * ph)
            pw = kOk[i][0], ph = kOk[i][1];
    }
    if (!pw) pw = 1280, ph = 720;
    *w = pw, *h = ph;
    return pw != wn || ph != hn;
}

// TOTK_RENDER_SCALE the way the menu takes it: 25..200, or 0 for "game" and anything unparsable. One reading for
// the page (engage_apply) and the pool (engage_heap_extra_kib): the settings menu can change the scale while the
// game runs, so both must agree on what a value means.
static int engage_scale_pct(void) {
    const char *s = cfg_value("TOTK_RENDER_SCALE");
    if (!strcmp(s, "game")) return 0;
    char *end;
    double pct = strtod(s, &end);
    if (end == s || *end || !isfinite(pct) || pct <= 0) return 0;
    if (pct < 25) return 25;
    return pct > 200 ? 200 : (int)lround(pct);
}

// Engage: guest memory above Switch's retail pool that this session's window size and 3D scale need. The game's
// render textures live in guest memory it maps (MapPhysicalMemory), and a scene change allocates the next scene's
// targets while the previous ones are still mapped, so the peak — not the steady state — has to fit. The display
// images and the UI are sized by the window (the engage_output patches write it into Unity's screen manager) even
// when DLSS makes the game draw smaller: a 4K window with DLSS Performance drawing 1080p still maps 4K display
// buffers. A long session of such a size ran Switch's retail pool out exactly at a scene change: the game's pool
// allocation failed, and the texture it then built from the failed pool arrived with no mip levels ("texture view
// levels -1/1", issue #2 — the first retry wanted 73 MiB more than retail). The two budgets are bytes per pixel
// above the 1920x1080 session the retail pool was sized for — 20 per window pixel for the three display images,
// their depth and the UI, 32 per scene pixel for the scene's colour and depth targets and the post chain that
// reads them. The pool is a cap, not an allocation (memory.c commits only the pages the game maps), so a generous
// budget costs address space that is never touched, while a tight one crashes at a scene change.
static uint64_t engage_heap_extra_kib(void) {
    unsigned w, h;
    engage_window_size(&w, &h);
    int pct = engage_scale_pct();
    // The DLSS mode divides what the game draws (engage_apply); with DLSS the scene is draw-sized whatever the
    // 3D scale says.
    const float shrink = !strcmp(cfg_value("TOTK_UPSCALER"), "dlss") ? dlss_shrink() : 1.0f;
    if (pct <= 0) pct = 100;   // the game's own scale stays within the draw size (measured 83 % in a map)
    unsigned dw = (unsigned)(w / shrink + 0.5f), dh = (unsigned)(h / shrink + 0.5f);
    uint64_t base = (uint64_t)BASE_W * BASE_H;
    uint64_t out = (uint64_t)w * h, scene = (uint64_t)(dw * pct / 100) * (dh * pct / 100);
    if (out <= base && scene <= base) return 0;   // the session Switch's retail pool was sized for
    double bytes = 20.0 * (double)(out > base ? out - base : 0) + 32.0 * (double)(scene > base ? scene - base : 0);
    return (uint64_t)ceil(bytes / 1024.0);
}

uint64_t res_heap_extra_kib(void) {
    if (RT_ENGAGE) return engage_heap_extra_kib();
    if (!bigger()) return 0;
    double grow = fmax(0.0, (double)R.ow * R.oh / (BASE_W * BASE_H) - 1.0) +
                  fmax(0.0, (double)R.sw * R.sh / (SCENE_W * SCENE_H) - 1.0);
    if (grow <= 0) return 0;
    return (uint64_t)ceil(DTA_KIB * (1.0 + grow) / 1024.0) * 1024 - DTA_KIB;
}

uint64_t res_heap_extra_bytes(void) { return ((res_heap_extra_kib() << 10) + 0x1fffff) & ~0x1fffffull; }

// ---- the HeapDef table. BYML version 2..7, little endian ("YB"): a hash node is {u8 0xC1, u24 count} and count
// entries {u24 key index, u8 type, u32 value}; an int (type 0xD1) is stored in the entry, so a size changes in place.
typedef struct { uint8_t *p; size_t n; uint32_t keys; } Byml;

static int u32_at(const Byml *b, size_t off, uint32_t *v) {
    if (off + 4 > b->n) return 0;
    memcpy(v, b->p + off, 4);
    return 1;
}

static const char *key_name(const Byml *b, uint32_t k) {
    uint32_t head, at;
    if (!u32_at(b, b->keys, &head) || (head & 0xff) != 0xc2 || k >= head >> 8 || !u32_at(b, b->keys + 4 + 4 * k, &at) ||
        b->keys + at >= b->n || !memchr(b->p + b->keys + at, 0, b->n - b->keys - at))
        return NULL;
    return (const char *)b->p + b->keys + at;
}

// The offset of the value of hash node `node`'s entry `name`, which must have type `type`; 0 when there is none.
static size_t field(const Byml *b, uint32_t node, const char *name, uint8_t type) {
    uint32_t head;
    if (!u32_at(b, node, &head) || (head & 0xff) != 0xc1) return 0;
    for (uint32_t i = 0; i < head >> 8; i++) {
        uint32_t e;
        if (!u32_at(b, node + 4 + 8 * (size_t)i, &e)) return 0;
        const char *k = key_name(b, e & 0xffffff);
        if (k && !strcmp(k, name)) return e >> 24 == type ? node + 8 + 8 * (size_t)i : 0;
    }
    return 0;
}

static size_t heap_size_field(const Byml *b, uint32_t heaps, const char *heap) {
    size_t at = field(b, heaps, heap, 0xc1);
    uint32_t node;
    return at && u32_at(b, at, &node) ? field(b, node, "Size", 0xd1) : 0;
}

int res_heapdef_build(const void *in, size_t n, void **out, size_t *out_n) {
    uint64_t extra = res_heap_extra_kib();
    *out = NULL;
    if (!extra) return 0;
    if (ZSTD_getDictID_fromFrame(in, n)) {
        rt_log("resolution: the HeapDef table needs a zstd dictionary; the game keeps its own resolution");
        return 0;
    }
    unsigned long long raw = ZSTD_getFrameContentSize(in, n);
    if (raw == ZSTD_CONTENTSIZE_UNKNOWN || raw == ZSTD_CONTENTSIZE_ERROR || raw > (64u << 20)) {
        rt_log("resolution: the HeapDef table is not a zstd frame with a size; the game keeps its own resolution");
        return 0;
    }
    Byml b = {malloc((size_t)raw), (size_t)raw, 0};
    if (!b.p) return 0;
    size_t got = ZSTD_decompress(b.p, b.n, in, n);
    uint32_t root, heaps = 0;
    uint16_t ver = 0;
    if (!ZSTD_isError(got) && got == b.n && b.n >= 16) memcpy(&ver, b.p + 2, 2);
    size_t heaps_at = 0, dta_at = 0, gfx_at = 0;
    if (ver >= 2 && ver <= 7 && !memcmp(b.p, "YB", 2) && u32_at(&b, 4, &b.keys) && u32_at(&b, 12, &root) &&
        (heaps_at = field(&b, root, "Heaps", 0xc1)) && u32_at(&b, heaps_at, &heaps)) {
        dta_at = heap_size_field(&b, heaps, "DynamicTextureAllocatorMem");
        gfx_at = heap_size_field(&b, heaps, "Graphics");
    }
    if (!dta_at || !gfx_at) {
        rt_log("resolution: the HeapDef table has no DynamicTextureAllocatorMem / Graphics sizes; the game keeps its own "
               "resolution");
        free(b.p);
        return 0;
    }
    int32_t dta, gfx;
    memcpy(&dta, b.p + dta_at, 4);
    memcpy(&gfx, b.p + gfx_at, 4);
    int32_t dta2 = dta + (int32_t)extra, gfx2 = gfx + (int32_t)extra;
    memcpy(b.p + dta_at, &dta2, 4);
    memcpy(b.p + gfx_at, &gfx2, 4);
    size_t cap = ZSTD_compressBound(b.n);
    void *z = malloc(cap);
    size_t zn = z ? ZSTD_compress(z, cap, b.p, b.n, 9) : 0;
    free(b.p);
    if (!z || ZSTD_isError(zn)) {
        free(z);
        return 0;
    }
    *out = z;
    *out_n = zn;
    rt_log("resolution: HeapDef DynamicTextureAllocatorMem %d -> %d KiB, Graphics %d -> %d KiB", dta, dta2, gfx, gfx2);
    return 1;
}

void res_heapdef_served(void) { R.heapdef_ok = 1; }

// ---- start: the patch page and the sets
static uint64_t pack(unsigned w, unsigned h) { return (uint64_t)h << 32 | w; }

// Which window/upscaler settings the live path has already applied. Each change writes the new sizes into the patch
// page and calls res_engage_live, which re-asks the game for its buffers (see below). On Engage the window size IS the
// game resolution, so it is tracked too: without it a size change never reached engage_apply and the game kept drawing
// the resolution it started with.
static unsigned g_live_seen;
static char g_live_up[8], g_live_mode[16], g_live_res[24], g_live_scale[8], g_live_window[24];

// The DLSS mode's upscale ratio (see vk_dlss.cpp mode_of): the game draws at 1/ratio of the target resolution and
// DLSS brings it up. DLAA (and FSR, which scales on the present) keeps the target size.
static float dlss_shrink(void) {
    if (strcmp(cfg_value("TOTK_UPSCALER"), "dlss")) return 1.0f;
    const char *m = cfg_value("TOTK_DLSS_MODE");
    if (!strcmp(m, "quality")) return 1.5f;                        // 66.7 % of the game resolution
    if (!strcmp(m, "balanced")) return 1.0f / 0.58f;               // 58 %
    if (!strcmp(m, "performance")) return 2.0f;                    // 50 %
    if (!strcmp(m, "ultra")) return 3.0f;                          // 33.3 %
    return 1.0f;   // DLAA, and anything unknown
}

// The size DLSS upscales to (Engage): the chosen game resolution after the window limit, before the DLSS mode
// divides it into the size the game actually draws. Zero until res_init ran.
static unsigned E_target[2];
// What Engage actually draws in, and its 3D scene (engage_apply): the overlay's lines (res_sizes) report these, not
// the TotK path's R, which Engage never fills.
static unsigned E_draw[2], E_scene[2];

void res_engage_target(unsigned out[2]) {
    out[0] = E_target[0];
    out[1] = E_target[1];
}

// What the game was told to draw and the resolution DLSS upscales that to, both as currently configured. The overlay
// reports these instead of the last present's sizes: those belong to the previous setting for a frame or two after a
// change, which showed a stale scene size against the new game resolution.
void res_engage_sizes(unsigned draw[2], unsigned target[2]) {
    draw[0] = E_draw[0], draw[1] = E_draw[1];
    target[0] = E_target[0], target[1] = E_target[1];
}

// Writes the wanted output size and 3D scale into the patch page and switches the sets. Called at start and again on
// every settings change (res_engage_live): the game reads these values when it builds its buffers and camera, so the
// change reaches the game without a restart.
static void engage_apply(const char *why) {
    // The window is the resolution: one setting, not a separate game size. The game composes its picture in the
    // window's size, and DLSS's mode divides that into what it renders. A picture larger than the window would be
    // scaled back down on its way to the screen, throwing away what DLSS upscaled. engage_window_size parses the
    // setting (one of the 16:9, 21:9 or 32:9 sizes Engage draws, the largest listed size inside a window that is
    // not one of them).
    unsigned w, h;
    int win = engage_window_size(&w, &h);
    if (win < 0)
        rt_log("resolution: TOTK_WINDOW_SIZE=%s is not <width>x<height>; the game draws 1920x1080",
              cfg_value("TOTK_WINDOW_SIZE"));
    else if (win > 0)
        rt_log("resolution: the window size %s is not a size Engage draws; the game uses %ux%u",
              cfg_value("TOTK_WINDOW_SIZE"), w, h);
    E_target[0] = w & ~1u, E_target[1] = h & ~1u;
    // DLSS Quality/Performance/Ultra Performance: the game draws smaller and DLSS upscales to the size above,
    // which is what the window presents (vk_dlss.cpp takes its output from res_engage_target). DLSS accepts inputs
    // well below 1280x720 (its own optimal size for 1080p Performance is 960x540), so only a floor that keeps the
    // buffer sane applies.
    const float shrink = dlss_shrink();
    if (shrink > 1.0f) {
        unsigned rw = (unsigned)(w / shrink + 0.5f) & ~1u, rh = (unsigned)(h / shrink + 0.5f) & ~1u;
        if (rw >= 640 && rh >= 360) {
            rt_log("resolution: DLSS x%.2f: the game draws %ux%u and DLSS upscales to %ux%u", shrink, rw, rh, w, h);
            w = rw, h = rh;
        } else rt_log("resolution: DLSS x%.2f on %ux%u would draw below 640x360; the game keeps %ux%u", shrink, w, h, w, h);
    }
    const char *s = cfg_value("TOTK_RENDER_SCALE");
    int pct = engage_scale_pct();
    float scale = 1;
    int fixed = strcmp(s, "game") != 0;
    // DLSS already divides the game resolution by its mode's ratio to decide what the game draws. A second shrink from
    // the 3D render scale would compound with it (1080p at Performance and 50 % would draw 480p), and the game's own
    // per-scene scale would break the exact ratio DLSS requires. So with DLSS the scene is drawn at exactly the size
    // DLSS computes: scale 1.0, the scene patch on, whatever the setting says.
    const int dlss = RT_ENGAGE && !strcmp(cfg_value("TOTK_UPSCALER"), "dlss");
    if (dlss) {
        fixed = 1;
        scale = 1.0f;
    } else if (pct > 0) {
        // Any percentage the player types, 25..200 (the menu's field allows the same range): clamped to the limits
        // and rounded to a whole percent. Below 25 the scene would be too coarse to see; above 200 the guest pool
        // and the GPU time grow far faster than the picture improves.
        fixed = 1;
        scale = pct / 100.0f;
    } else {
        fixed = 0;
        if (strcmp(s, "game"))
            rt_log("resolution: Engage render scale %s is not a percentage; using game", s);
    }
    int output = rt_patch_set("engage_output"), scene = rt_patch_set("engage_scene");
    if (output < 0 || scene < 0) {
        rt_log("resolution: regenerate Engage C with its resolution patch sets to apply these settings");
        return;
    }
    uint8_t *page = rt_patch_page();
    memcpy(page + 64, &w, 4);
    memcpy(page + 68, &h, 4);
    memcpy(page + 72, &scale, 4);
    // engage_output stays on even at the game's own size: its sites feed a store Unity makes while it sets up its
    // display, so a size switched off here would leave the last written value in Unity's ScreenManager fields. Turning
    // it off at 1280x720 left the game drawing 720p after a return to a larger size.
    rt_patch_switch(output, 1);
    // engage_scene replaces a load, so switching it off reads the asset's own renderScale: no stale value, and "game"
    // keeps meaning "whatever the game chose".
    rt_patch_switch(scene, fixed);
    // Ultrawide output: Engage's canvases scale with the screen width (CanvasScaler MatchWidthOrHeight), so on an
    // output wider than 16:9 the interface grows past the screen height and menus are cropped at the top and bottom.
    // engage_ui makes the CanvasScaler take its Expand path, the smaller of the width and height ratios (the height
    // ratio on an ultrawide screen), so the 1080-high layout stays whole and the extra width goes to the sides. At
    // 16:9 every CanvasScaler mode gives the same scale, and the set stays off (the original code runs).
    const int wide = (uint64_t)E_target[0] * 9 > (uint64_t)E_target[1] * 16;
    int ui = rt_patch_set("engage_ui");
    if (ui >= 0) rt_patch_switch(ui, wide);
    else if (wide) rt_log("resolution: ultrawide output needs the engage_ui patch set; regenerate Engage C to fit the menus");
    // what the overlay reports (res_sizes): the size drawn and the 3D scene inside it
    E_draw[0] = w, E_draw[1] = h;
    E_scene[0] = (unsigned)(w * scale + 0.5f), E_scene[1] = (unsigned)(h * scale + 0.5f);
    rt_log("resolution: Engage output %ux%u, 3D scale %s%s (%s)", w, h,
           dlss ? "100" : s, dlss ? "% (DLSS sets the ratio)" : fixed ? "%" : " (game controlled)", why);
    // The settings menu can raise the scale while the game runs and push it to rebuild its buffers for the change
    // (res_engage_live): the guest pool must cover the new scene before that rebuild starts. mem_init sized the
    // pool from the settings the session started with; mem_pool_grow only raises, so scaling back down keeps the
    // headroom, and an explicit TOTK_APP_POOL (mem_init) pins the cap for the whole session. The pool sizing reads
    // the raw scale, not the DLSS-pinned one: the upscaler is itself a live setting.
    uint64_t extra = res_heap_extra_bytes();
    if (mem_pool_grow(extra))
        rt_log("resolution: Engage guest pool raised to %llu MiB above Switch's retail for the 3D scale (%s)",
               (unsigned long long)(extra >> 20), why);
}

static void engage_init(void) {
    engage_apply("start");
    // The guest pool mem_init already sized from these same settings: name the extra once, so a log that runs out
    // of guest memory at a scene change says what it had above Switch's retail pool.
    uint64_t extra = res_heap_extra_bytes();
    if (extra)
        rt_log("resolution: Engage guest pool %llu MiB above Switch's retail for the window size and 3D scale%s",
               (unsigned long long)(extra >> 20), mem_pool_pinned() ? " (TOTK_APP_POOL pins this session's cap)" : "");
    // the live path remembers what start already applied, so the first settings change is the first change
    snprintf(g_live_res, sizeof g_live_res, "%s", cfg_value("TOTK_OUTPUT_RES"));
    snprintf(g_live_up, sizeof g_live_up, "%s", cfg_value("TOTK_UPSCALER"));
    snprintf(g_live_mode, sizeof g_live_mode, "%s", cfg_value("TOTK_DLSS_MODE"));
    snprintf(g_live_scale, sizeof g_live_scale, "%s", cfg_value("TOTK_RENDER_SCALE"));
    snprintf(g_live_window, sizeof g_live_window, "%s", cfg_value("TOTK_WINDOW_SIZE"));
    g_live_seen = 1;
}

void res_init(void) {
    if (RT_ENGAGE) { engage_init(); return; }
    if (!bigger()) {
        rt_log("resolution: the game's own (output 1920x1080, scene 1600x900)");
        return;
    }
    int output = rt_patch_set("output"), scene = rt_patch_set("scene");
    if (output < 0 || scene < 0) {
        rt_log("resolution: the generated C has no output and scene patch sets; the game keeps its own resolution");
        return;
    }
    fs_init();   // romfs.c serves the grown HeapDef from here on (res_heapdef_served)
    if (res_heap_extra_kib() && !R.heapdef_ok) {   // sizes at or below the shipped ones fit the shipped heaps
        rt_log("resolution: no grown HeapDef table; the game keeps its own resolution");
        return;
    }
    uint8_t *page = rt_patch_page();
    double k = RT_V143 ? (double)R.ow / BASE_W : 1.0;   // 1.4.3's own scaling of the scene with the output width
    int scene_on = R.scene_set || (!RT_V143 && (R.ow != BASE_W || R.oh != BASE_H));
    float sc[2] = {(float)(R.sw / k), (float)(R.sh / k)};
    uint64_t out = pack(R.ow, R.oh), none = 0;
    memcpy(page + 16, sc, sizeof sc);
    memcpy(page + 32, &out, 8);
    memcpy(page + 40, &none, 8);
    memcpy(page + 48, &out, 8);
    rt_patch_switch(output, R.ow != BASE_W || R.oh != BASE_H);
    rt_patch_switch(scene, scene_on);
    R.on = 1;
    // Another shape than 16:9 (more than 1% off): the camera takes the output's ratio (recomp/patches-v121.txt and
    // patches-v143.txt, set aspect), so a 21:9 output shows more of the world at the sides instead of a stretched 16:9 view. The HUD's layouts
    // for that shape come from romfs-patches-<w>x<h> (romfs.c overlay_init, tools/make_romfs_patches.py --aspect).
    double ratio = (double)R.ow / R.oh, game = (double)BASE_W / BASE_H;
    int aspect = rt_patch_set("aspect");
    if (!res_is_16x9(R.ow, R.oh)) {
        if (aspect < 0) {
            rt_log("resolution: output %ux%u is not 16:9 and this game version has no camera aspect patch; the view "
                   "is stretched", R.ow, R.oh);
        } else {
            float r = (float)ratio;
            memcpy(page + 56, &r, sizeof r);
            rt_patch_switch(aspect, 1);
            rt_log("resolution: camera aspect ratio %.4f (16:9 is %.4f)", ratio, game);
        }
    } else {
        rt_patch_switch(aspect, 0);   // the page holds no ratio
    }
    rt_log("resolution: output %ux%u, scene %ux%u%s; texture heap +%llu KiB", R.ow, R.oh, R.sw, R.sh,
           scene_on ? "" : " (the game's own 5/6 of the output)", (unsigned long long)res_heap_extra_kib());
}

// 16:9 within 1% (1366x768 counts): the shape the game's own layouts and camera are made for.
int res_is_16x9(unsigned w, unsigned h) {
    double rel = ((double)w / h) / ((double)BASE_W / BASE_H);
    return rel >= 0.99 && rel <= 1.01;
}

// The game resolution asks for a romfs-patches-<w>x<h> overlay: it is not 16:9 and the game version has the camera
// aspect patch (set aspect); the UI layouts of another shape only fit a camera that follows the same shape.
int res_wants_wide_overlay(const unsigned out[2]) {
    return !res_is_16x9(out[0], out[1]) && rt_patch_set("aspect") >= 0;
}

// Field of view (TOTK_FOV, percent of the game's own, 70..140, live): the camera's vertical view angle times the
// factor on page +60 (recomp/patches-v143.txt, set fov). The horizontal angle follows through the aspect ratio. 100
// switches the set off, so the camera code is the game's own. Runs on a settings change (gfx_present.c
// window_settings_live), the first time at the first present.
#define FOV_MIN 70
#define FOV_MAX 140
void res_fov_live(void) {
    static int set = -2, shown = 100;
    if (set == -2) set = rt_patch_set("fov");
    int pct = cfg_int("TOTK_FOV");
    pct = pct < FOV_MIN ? FOV_MIN : pct > FOV_MAX ? FOV_MAX : pct;
    if (pct == shown) return;
    shown = pct;
    if (set < 0) {
        rt_log("resolution: this game version has no field-of-view patch; TOTK_FOV=%d does nothing", pct);
        return;
    }
    float k = pct / 100.0f;
    memcpy((uint8_t *)rt_patch_page() + 60, &k, sizeof k);   // before the switch: a site that sees it on reads k
    rt_patch_switch(set, pct != 100);
    rt_log("resolution: field of view %d%% of the game's", pct);
}

// The live path for the resolution and upscaler settings (gfx_present.c window_settings_live, every settings change).
// The patch page's size and scale are rewritten here, so the game sees the new values the next time it builds its
// buffers or reads its camera scale — no restart.
void res_engage_live(void) {
    if (!RT_ENGAGE) return;
    const char *res = cfg_value("TOTK_OUTPUT_RES"), *up = cfg_value("TOTK_UPSCALER");
    const char *mode = cfg_value("TOTK_DLSS_MODE"), *scale = cfg_value("TOTK_RENDER_SCALE");
    // TOTK_WINDOW_SIZE is part of the comparison: on Engage the window size is the game resolution (engage_apply), so
    // a window change that did not reach engage_apply left the game drawing the size it started with.
    const char *win = cfg_value("TOTK_WINDOW_SIZE");
    if (g_live_seen && !strcmp(res, g_live_res) && !strcmp(up, g_live_up) && !strcmp(mode, g_live_mode) &&
        !strcmp(scale, g_live_scale) && !strcmp(win, g_live_window))
        return;
    snprintf(g_live_res, sizeof g_live_res, "%s", res);
    snprintf(g_live_up, sizeof g_live_up, "%s", up);
    snprintf(g_live_mode, sizeof g_live_mode, "%s", mode);
    snprintf(g_live_scale, sizeof g_live_scale, "%s", scale);
    snprintf(g_live_window, sizeof g_live_window, "%s", win);
    int first = !g_live_seen;
    g_live_seen = 1;
    engage_apply(first ? "start" : "settings changed");
    // Unity re-reads the display and rebuilds its buffers when the console changes operation mode (docked to handheld
    // and back), which is how a resolution change happens on the real hardware. Push that notification after a live
    // change so the new size in the patch page is picked up without a restart; the mode itself stays as configured.
    if (!first) {
        // The game decides to rebuild its display when the *reported* console mode changes, not when a notification
        // arrives: Unity reads nn::oe::GetOperationMode and compares it with what it saw last. So flip the reported
        // mode for a second around the notifications.
        ov_operation_mode_flip();
        oe_push_message(OE_MSG_OPERATION_MODE_CHANGED);
        oe_push_message(OE_MSG_PERFORMANCE_MODE_CHANGED);
        rt_log("resolution: pushed the operation-mode change so the game rebuilds its buffers");
    }
}

void res_wanted(unsigned out[2]) {
    decide();
    out[0] = R.ow, out[1] = R.oh;
}

void res_sizes(unsigned out[2], unsigned scene[2]) {
    if (RT_ENGAGE) {   // Engage fills its own pair in engage_apply; the TotK fields stay at their defaults
        out[0] = E_draw[0] ? E_draw[0] : BASE_W, out[1] = E_draw[1] ? E_draw[1] : BASE_H;
        scene[0] = E_scene[0] ? E_scene[0] : SCENE_W, scene[1] = E_scene[1] ? E_scene[1] : SCENE_H;
        return;
    }
    decide();
    out[0] = R.on ? R.ow : BASE_W, out[1] = R.on ? R.oh : BASE_H;
    scene[0] = R.on ? R.sw : SCENE_W, scene[1] = R.on ? R.sh : SCENE_H;
}
