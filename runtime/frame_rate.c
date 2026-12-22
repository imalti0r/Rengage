// Adapted from MacNativeGames games/totk/runtime/game_patches.c @ ebe621d (MIT, Copyright (c) 2026 MacNativeGames
// contributors): runtime_frame_step_update (2338bb0: no 1/120 s floor) and the speed survey's player chain
// (world_survey.c player_actor).
// Frame rate: the frame limit and the real-time frame step, the host half of the patch sets fps60, realtime and cloth
// (build tables patches-v121.txt, patches-v143.txt).
//
// TotK's adaptive present-interval controller (main+0x8f26c8) turns the main thread's measured work into a number of
// 60 Hz ticks clamped to [minimum, maximum]; shipping data sets the minimum to 2 (30 fps), the set fps60 lowers it to
// 1. The controller still raises the interval when a frame does not fit. Shipping code then steps the game by whole
// vsyncs (VFR step main+0x7ede6c: ratio = interval * 0.5, seconds = interval / 60; global ratio at main+0x8f2394), so
// game speed is right only when frames take exactly their interval. With the set realtime both read the patch page
// instead: +0 ratio = seconds * 30, +4 seconds (1.4.3: +8 interval = seconds * 60, the producer's nominal interval
// before its half-step coefficient), the moving average of the last 5 display intervals, at most 1/15 s
// (slower frames slow the game down, as on the console), no lower bound, so a higher frame-rate cap only changes the
// pacer (frame_step_cap_ns, TOTK_FPS_LIMIT). The set cloth gives hair and cloth the same clock and needs realtime.
//
// The sample is the display time the pacer gives each present (nvnQueuePresentTexture), so the step follows the
// frames as shown, pacing waits included. With the step on, the pacer ignores the game's interval and holds a frame
// only to the frame limit (nvn_api_obj.c present_period): the controller's 2 or 3 vsyncs would only add latency. The
// vsync event stays at 60 Hz whatever the limit: the game does not wait for it each frame (1.4.3 shows its title at 144
// fps with the event at 60 Hz).
// One 64-bit and one 32-bit store per present; the guest reads the floats on its own threads, and each stays finite
// and in range whichever store it sees.
//
// The world clock (frame_step_world_us) sums the steps from the first present that finds the player actor away from
// the origin, where the title screen keeps it: the end of the first save load. Recorded and scripted input
// (input.c) runs on it, so a replay presses at the same game time at any frame rate and after a first load of any
// length; a later load (fast travel) still shifts what follows by its length.
//
// TOTK_TRACE=perf adds a line per 120 presents: fps, the game seconds stepped against wall seconds, and with
// TOTK_SPEED_PROBE=1 the player's position and ground speed (an independent check: Link runs at the same speed at
// any frame rate when game time follows wall time).
//
// Engage has no patch-page step of its own: Unity keeps its own clock, so the host can move the pacer. The frame-rate
// setting (TOTK_FPS_LIMIT) itself selects 90 or 120 FPS at startup and turns on the whole experimental path: the pacer
// cap, the guest vsync event rate, the fixed step and the exploration movement deltas. It is read once, because Unity
// caches its vsync count in scene logic and a live change would split the guest's clock from the pacer. The environment
// switches stay available for tests and A/B runs: ENGAGE_EXPERIMENTAL_FPS=90 or 120 still raises a 60 selection to
// that rate (still requiring ENGAGE_VSYNC_TEST=1, as before), ENGAGE_FIXED_TEST=0 still switches the fixed step off,
// and an explicit 30 selection stays 30. ENGAGE_TIMING_TRACE=1 prints measured present counts, wall time, display
// spacing and the guest's present intervals once per 120 presents, with the guest's stepped time reported as an
// estimate because the host cannot read it. These rates are experimental: they make no release claim, and
// docs/engage-timing.md lists the hooks that are missing before one is possible.
#include <math.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "cfg.h"
#include "engage_timing.h"
#include "gfx.h"
#include "host.h"
#include "module_layout.h"
#include "platform/platform.h"

#define STEP_SAMPLES 5
#define STEP_MAX_S (1.0 / 15.0)    // longest step; a longer frame slows the game down
#define STEP_RESET_S 0.25          // a gap this long (loading, a debugger) restarts the average
#define STEP_FIRST_S (1.0 / 60.0)

static _Atomic uint64_t *step_word;   // patch page +0: ratio (low float), seconds (high float)
static double step_now = STEP_FIRST_S;   // the step the patch page holds: what the game steps each frame
static _Atomic uint32_t *step_interval;   // patch page +8: seconds * 60 (patches-v143.txt realtime)
static uint64_t last_ns;
static double samples[STEP_SAMPLES];
static unsigned sample_count, sample_next;

static void step_store(float seconds) {
    step_now = seconds;
    float ratio = seconds * 30.0f, interval = seconds * 60.0f;
    uint32_t lo, hi, iv;
    memcpy(&lo, &ratio, 4);
    memcpy(&hi, &seconds, 4);
    memcpy(&iv, &interval, 4);
    atomic_store_explicit(step_word, (uint64_t)lo | (uint64_t)hi << 32, memory_order_release);
    atomic_store_explicit(step_interval, iv, memory_order_release);
}

static void frame_limit_live(void);
static void fixed_init(void);   // Engage fixed step (set engage_fixed): decided once, before the first frame
static int fixed_on;            // the set is on and frame_rate.c publishes a step each present (fixed_init)
enum { ENGAGE_HZ_SOURCE_NONE, ENGAGE_HZ_SOURCE_SETTING, ENGAGE_HZ_SOURCE_ENV };
static int limit_from_setting;   // the 90/120 in effect came from TOTK_FPS_LIMIT, not the environment switch
static int engage_hz_source(void);

static const char *engage_hz_source_name(int source) {
    return source == ENGAGE_HZ_SOURCE_SETTING ? "from the frame-rate setting" : "from ENGAGE_EXPERIMENTAL_FPS";
}

// ---- ENGAGE_TIMING_TRACE=1 (Engage only): what the host can measure at the present boundary
// Every number is marked measured or estimated, because only the first kind may be used as evidence.
//   measured   presents counted at nvnQueuePresentTexture, the host clock (kern_now_ns) at those calls, the spacing
//              between consecutive calls, and the display time the pacer scheduled for each (frame_rate.c has no
//              access to Unity's clock, so nothing below reads the guest's own frame time)
//   estimated  the guest's stepped time, from its present interval in 60 Hz ticks (interval / 60 s). That is what the
//              shipped controller asks for, not what Unity's clock advanced, and it is the only figure here that is not
//              a host measurement.
static int timing_trace = -1;
static int tt_started;
static uint64_t tt_wall0, tt_wall_last, tt_slot0, tt_slot_last;
static uint64_t tt_presents, tt_ticks, tt_hist[5];   // tt_hist: host spacing <8, 8-12, 12-18, 18-25, 25+ ms
static double tt_spacing;

static int timing_trace_on(void) {
    if (timing_trace < 0) {
        const char *e = RT_ENGAGE ? getenv("ENGAGE_TIMING_TRACE") : NULL;
        timing_trace = e && !strcmp(e, "1");
    }
    return timing_trace;
}

// fixed_tick: the step the Engage fixed set published for the frame that just ran, or -1 when that set is off. With it
// on the present interval no longer describes what the guest stepped, so the trace counts the scheduled step instead of
// an estimate and says so.
static void timing_report(uint64_t display_ns, int interval, int fixed_tick) {
    uint64_t now = kern_now_ns();
    if (!now) now = display_ns;   // a run without a host clock still traces, on the pacer's times
    uint64_t tick = fixed_tick >= 0 ? (uint64_t)fixed_tick : interval > 0 ? (uint64_t)interval : 1;
    // A display time of 0 is the first present of a run, so the start needs its own flag, not a zero test. The first
    // present counts: a window is 120 presents, and its first one has no spacing to measure.
    if (!tt_started || now < tt_wall_last || display_ns < tt_slot_last) {   // first present, or time went backwards
        tt_started = 1;
        tt_wall0 = tt_wall_last = now;
        tt_slot0 = tt_slot_last = display_ns;
        tt_presents = 1;
        tt_ticks = tick;
        tt_spacing = 0;
        memset(tt_hist, 0, sizeof tt_hist);
        return;
    }
    tt_presents++;
    tt_ticks += tick;
    double ms = (double)(now - tt_wall_last) * 1e-6;   // measured: host time between two presents
    tt_wall_last = now;
    tt_slot_last = display_ns;
    tt_spacing += ms;
    tt_hist[ms < 8 ? 0 : ms < 12 ? 1 : ms < 18 ? 2 : ms < 25 ? 3 : 4]++;
    if (tt_presents < 120) return;
    double wall = (double)(now - tt_wall0) * 1e-9;                  // measured
    double slot = (double)(display_ns - tt_slot0) * 1e-9;           // measured, the pacer's schedule
    double est = (double)tt_ticks / 60.0;                           // scheduled with the fixed set, else estimated
    // 120 presents span 119 spacings, so the rate divides by that, not by the count.
    double fps = wall > 0 ? (double)(tt_presents - 1) / wall : 0.0;
    rt_log("engage timing: measured %llu presents in %.3f s (%.1f fps), host spacing mean %.2f ms "
           "<8/8-12/12-18/18-25/25+ %llu/%llu/%llu/%llu/%llu, pacer scheduled %.3f s; %s guest step %.3f s "
           "(%.3f s per wall s) from %s %d",
           (unsigned long long)tt_presents, wall, fps,
           tt_presents > 1 ? tt_spacing / (double)(tt_presents - 1) : 0.0,
           (unsigned long long)tt_hist[0], (unsigned long long)tt_hist[1], (unsigned long long)tt_hist[2],
           (unsigned long long)tt_hist[3], (unsigned long long)tt_hist[4], slot,
           fixed_tick >= 0 ? "scheduled" : "estimated", est, wall > 0 ? est / wall : 0.0,
           fixed_tick >= 0 ? "scheduled steps, last" : "present interval", (int)tick);
    // Engage physics diagnostics (patch set engage_physics, TOTK_ENGAGE_PHYS_TRACE=1): the sites store what the guest
    // itself computed, so these are Unity's own numbers, not host estimates. +96 is the base timestep the guest passed
    // to UpdateTimeScale, before its own multiply, so it is a duration and not necessarily a scale. +92 is the
    // argument the guest handed its fixedDeltaTime setter, which is the duration a fixed step advanced. +100..+116
    // count entries into each FixedUpdate driver. Those counters count entries per instance, not simulation ticks, so
    // they only say which drivers ran in the window; they are the acceptance check for timing, not a physics
    // measurement. Neither stored duration is divided by wall time: a steps-per-second figure needs the guest's tick
    // count, which the host does not have, so it is not printed.
    if (rt_patch_enabled(rt_patch_set("engage_physics"))) {
        const uint8_t *page = rt_patch_page();
        if (page) {
            float base_dt = 0, setter_dt = 0;
            uint32_t entries[5];
            memcpy(&base_dt, page + 96, 4);     // the guest's UpdateTimeScale argument, before its multiply
            memcpy(&setter_dt, page + 92, 4);   // the guest's fixedDeltaTime setter argument
            for (int i = 0; i < 5; i++) memcpy(&entries[i], page + 100 + 4 * i, 4);
            rt_log("engage physics: base timestep %.6f s, fixedDeltaTime setter %.6f s; "
                   "FixedUpdate entries SolverManager %u, GrounderFBBIK %u, CinemachineTargetGroup %u, "
                   "AsyncFixedUpdateTrigger %u, ObservableFixedUpdateTrigger %u (per-instance entries, not ticks)",
                   base_dt, setter_dt, (unsigned)entries[0], (unsigned)entries[1], (unsigned)entries[2],
                   (unsigned)entries[3], (unsigned)entries[4]);
        }
    }
    // The present that closed the window also opens the next one, so no present is counted twice or dropped.
    tt_wall0 = tt_wall_last = now;
    tt_slot0 = tt_slot_last = display_ns;
    tt_presents = 1;
    tt_ticks = tick;
    tt_spacing = 0;
    memset(tt_hist, 0, sizeof tt_hist);
}

// ---- ENGAGE_VSYNC_TEST=1: exploration movement at an experimental rate
// The fps60 sites (patches-engage-v200.txt) halve HubUtil's per-update speed and turn rate and quarter its
// acceleration, which is right at 60 Hz. A higher rate needs a different factor, and the sites cannot know it, so they
// add the patch page's float deltas (+76 speed and turn rate, +80 acceleration) to those constants before multiplying.
// The deltas make the constants 30/hz and (30/hz)^2, which keeps distance per second and acceleration per second
// squared equal to the 30 Hz original. The deltas are written whenever the rate in effect is 90 or 120 (from the
// frame-rate setting or from ENGAGE_EXPERIMENTAL_FPS), and also require ENGAGE_VSYNC_TEST=1 when the rate came from
// the environment switch (that marker was originally required for the environment-only path). Without the marker set
// (a table generated before these sites) nothing is written, and the page's zeroes leave the 60 Hz values alone.
static int engage_motion_wanted(void);
static void engage_motion_write(float speed, float accel) {
    uint8_t *page = rt_patch_page();
    if (!page) return;
    memcpy(page + 76, &speed, 4);
    memcpy(page + 80, &accel, 4);
}

static int engage_motion_wanted(void) {
    if (engage_hz_source() == ENGAGE_HZ_SOURCE_SETTING) return 1;
    const char *e = getenv("ENGAGE_VSYNC_TEST");
    return e && !strcmp(e, "1");
}

static void engage_motion_init(int hz) {
    if (rt_patch_set("engage_motion") < 0) return;
    if (!engage_motion_wanted()) return;
    double per = 30.0 / hz;                       // updates per second, against the 30 Hz original
    float speed = (float)(per - 0.5), accel = (float)(per * per - 0.25);
    uint8_t *page = rt_patch_page();
    if (!page) return;
    engage_motion_write(speed, accel);
    rt_log("frame rate: exploration speed and turn rate %.4f, acceleration %.4f per update (page +76/+80), "
           "%d fps (experimental, not a release setting)", 0.5 + speed, 0.25 + accel, hz);
}

// Per present with the fixed step on: the per-update movement follows the measured frame interval, so
// a 90 or 120 target that actually runs at 30 FPS keeps the 30 Hz movement scale. Same gates as the
// startup write above; without the marker set nothing is written.
static int engage_motion_interval(uint64_t elapsed_ns) {
    if (!RT_ENGAGE || rt_patch_set("engage_motion") < 0) return 0;
    if (engage_experimental_hz() == 0) return 0;
    if (!engage_motion_wanted()) return 0;
    double per = 30.0 * (double)elapsed_ns * 1e-9;
    if (per < 30.0 / 240.0) per = 30.0 / 240.0;
    if (per > 1.0) per = 1.0;
    float speed = (float)(per - 0.5), accel = (float)(per * per - 0.25);
    engage_motion_write(speed, accel);
    return 1;
}

void frame_step_init(void) {
    if (RT_ENGAGE) {
        frame_limit_live();
        fixed_init();   // before the line below, which says what the guest's fixed count does
        rt_log("frame rate: Engage %.0f fps target (restart to change); %s", frame_step_limit_hz(),
               fixed_on ? "the set engage_fixed schedules the guest's fixed count" : "native Unity timing");
        int hz = engage_experimental_hz();
        if (hz) engage_motion_init(hz);
        if (timing_trace_on())
            rt_log("frame rate: ENGAGE_TIMING_TRACE=1, measured presents and display spacing per 120 presents, "
                   "guest step time is %s (not a release probe)",
                   fixed_on ? "the scheduled step plus the guest's own readback" : "an estimate");
        return;
    }
    int fps60 = rt_patch_set("fps60"), realtime = rt_patch_set("realtime"), cloth = rt_patch_set("cloth");
    if (realtime < 0) {
        rt_log("frame rate: no patch table, shipping 30 fps whole-vsync steps");
        return;
    }
    if (!rt_patch_enabled(realtime) && rt_patch_enabled(cloth)) {
        rt_patch_disable(cloth);
        rt_log("frame rate: cloth clock off, it needs the real-time step (TOTK_REALTIME=0)");
    }
    if (rt_patch_enabled(realtime)) {
        step_word = (_Atomic uint64_t *)rt_patch_page();
        step_interval = (_Atomic uint32_t *)((uint8_t *)rt_patch_page() + 8);
        step_store((float)STEP_FIRST_S);
    }
    frame_limit_live();   // TOTK_FPS_LIMIT decides the set fps60 from the start
    rt_log("frame rate: present interval %s, %s", rt_patch_enabled(fps60) ? "1..3 (above 30 fps)" : "2..3 (shipping 30 fps)",
           step_word ? "real-time step (5-frame average of display intervals, at most 1/15 s)" : "whole-vsync steps");
}

// The frame limit (menu, TOTK_FPS_LIMIT, live): 30, 60, 90, 120, 144, any whole rate from 30 to 360, or display (the
// refresh rate of the window's monitor). Unset, the older TOTK_FPS60=0 still means 30. A limit of 30 switches the set
// fps60 off (the shipping minimum interval 2), every other limit switches it on; the controller reads its minimum
// interval from the patched sites each frame. With the real-time step the pacer holds frames to the limit; above 60
// only the pacer changes, as the step has no lower bound. Without it the game steps whole 60 Hz vsyncs and the pacer
// follows the game's interval, so the limit stops at 60.
#define LIMIT_MIN_HZ 30
#define LIMIT_MAX_HZ 360
static int fps60_set = -2;
static unsigned limit_seen;
static int limit_read;
static int limit_hz = -1;   // 0: display; -1 before the first read

// ---- Engage high-refresh experiment
// Unity owns Engage's clock, so the host can move only the pacer. Only 90 and 120 are accepted: rates the shipped
// controller does not produce, so a wrong value cannot pass for a normal setting. They come from the frame-rate
// setting (TOTK_FPS_LIMIT, which needs no environment variable) or, for tests and A/B runs, from the
// ENGAGE_EXPERIMENTAL_FPS switch, which still raises a 60 selection to 90 or 120 and still needs ENGAGE_VSYNC_TEST=1
// for the fixed step, movement deltas and guest vsync event. An explicit 30 selection stays 30 whatever the
// environment says. The decision is made once at startup because Unity caches its vsync count in scene logic at
// startup and a later change would leave the guest's clock and the pacer on different periods. Every other value
// keeps the shipped 60 fps ceiling; none of this applies to TotK, which has its own TOTK_FPS_LIMIT.
static int experimental_hz = -1;   // the switch: 0 off; -1 before the first read
static int experimental_switch(void) {
    if (experimental_hz < 0) {
        experimental_hz = 0;
        const char *e = RT_ENGAGE ? getenv("ENGAGE_EXPERIMENTAL_FPS") : NULL;
        if (e && *e) {
            // Digits only: strtol alone would accept leading spaces and a sign, and a value that only nearly spells a
            // rate should be reported as wrong rather than silently taken.
            char *end;
            long n = strtol(e, &end, 10);
            if (*e >= '0' && *e <= '9' && !*end && (n == 90 || n == 120)) {
                experimental_hz = (int)n;
                rt_log("frame rate: ENGAGE_EXPERIMENTAL_FPS=%ld, experimental high-refresh cap, not a release setting",
                       n);
            } else {
                rt_log("frame rate: ENGAGE_EXPERIMENTAL_FPS=%s is not 90 or 120; 60 fps", e);
            }
        }
    }
    return experimental_hz;
}

// Where the 90/120 rate in effect came from, decided once: a startup selection of 90 or 120 in the frame-rate
// setting needs no environment variable; otherwise ENGAGE_EXPERIMENTAL_FPS raises a 60 selection to that rate and
// still requires ENGAGE_VSYNC_TEST=1 for the experimental sets. An explicit 30 selection stays 30.
static int engage_hz_source(void) {
    if (!RT_ENGAGE) return ENGAGE_HZ_SOURCE_NONE;
    if (limit_hz < 0) frame_limit_live();
    if (limit_hz != 90 && limit_hz != 120) return ENGAGE_HZ_SOURCE_NONE;
    return limit_from_setting ? ENGAGE_HZ_SOURCE_SETTING : ENGAGE_HZ_SOURCE_ENV;
}

// The rate in effect when it is 90 or 120, from the frame-rate setting or from ENGAGE_EXPERIMENTAL_FPS, and 0
// otherwise (30, 60 or TotK).
int engage_experimental_hz(void) {
    if (!RT_ENGAGE) return 0;
    if (limit_hz < 0) frame_limit_live();
    if (limit_hz == 90 || limit_hz == 120) return limit_hz;
    return 0;
}

// ---- Engage fixed step (set engage_fixed): the guest's fixed count follows elapsed host time
// At 90 or 120 presents per second the guest must still advance 60 ticks per second of frames, so the fixed
// count it reads cannot be one tick per frame. This file owns the host half: it publishes one decision per
// present and reads back what the guest consumed. The guest half is the set's getter sites, added to the
// patch table elsewhere: the tail branch stores the value it returned at page +88 and the second site stores
// it at page +120, which is the only way the host learns that the guest ran. The page layout is the contract
// between the two halves, and it is fixed here because the page offsets belong to the sets that use them:
//   +76  float   speed and turn-rate delta (30/hz per update, minus the 60 Hz 0.5 constant)
//   +80  float   acceleration delta ((30/hz)^2 per update, minus the 60 Hz 0.25 constant)
//   +84  uint32  the step published for the frame that runs next (0, 1 or 2 60 Hz ticks), host writes, guest reads
//   +88  uint32  the step the first getter returned, guest writes, host resets it to FIXED_NONE every present
//   +120 uint32  the step the second site returned, guest writes, host resets it to FIXED_NONE every present
// Bytes 0..75 stay as the other sets left them (+0/+4/+8 the TotK step, +16..+75 the resolution sets).
//
// The decision follows the monotonic host clock (kern_now_ns), not the present count: each present measures
// the interval since the previous one and publishes the whole 60 Hz ticks due for it, at most 2 per frame
// (native Engage only ever sets a fixed count of 0, 1 or 2), carrying the fractional remainder. When more
// than 2 ticks are due the step is capped at 2 and the excess is counted as discarded. An interval longer
// than 250 ms is a gap (pause or loading): it publishes 0 and clears the remainder. A backwards or
// non-advancing clock restarts the baseline without publishing a tick. The first present only establishes
// the baseline and keeps the step published before it (1). It runs once per present, never on the getter:
// a getter that ran twice in one frame must see the same number both times.
//
// Off unless all of this holds, decided once in frame_step_init before the first frame: the build has the set,
// the rate in effect is 90 or 120 (from the frame-rate setting, which needs no environment variable, or from
// ENGAGE_EXPERIMENTAL_FPS, which also requires ENGAGE_VSYNC_TEST=1), and ENGAGE_FIXED_TEST is not 0.
// ENGAGE_FIXED_TEST=0 keeps it off for an A/B run against the shipped one-tick-per-frame path. Every other
// case switches the set off, so a normal 30/60 run, a TotK run and a table without the set all keep the
// game's own getter code untouched.
#define FIXED_NONE 0xffffffffu
#define FIXED_PAGE_STEP 84     // +84: the step published for the next frame
#define FIXED_PAGE_GUEST 88    // +88: what the first getter returned (guest write, host reset)
#define FIXED_PAGE_GUEST2 120  // +120: what the second site returned (guest write, host reset)
static int fixed_set = -2;     // rt_patch_set("engage_fixed"): -2 before the first read, -1 without the set
static int fixed_hz;           // 90 or 120 while fixed_on
static EngageFixedClock fixed_clock;   // elapsed-time accumulator (engage_timing.h)
static uint32_t fixed_step;    // the step published for the frame that runs next: 0, 1 or 2
static _Atomic uint32_t *fixed_pub, *fixed_guest, *fixed_guest2;
static unsigned fixed_read1[4], fixed_read2[4];   // guest readback counts: 0, 1, 2, unread
static unsigned fixed_sched, fixed_due, fixed_discarded, fixed_gaps, fixed_presents;
static uint64_t fixed_wall_ns, fixed_gap_ns;

// Classify one guest readback as 0, 1, 2 or unread (3). Anything else, including the reset sentinel and a
// value the host never published, means the site did not answer this frame and is never folded into zero.
static unsigned fixed_read_slot(uint32_t seen) {
    return seen <= 2 ? seen : 3;
}

// One present: collect what the guest consumed in the frame that just ended, measure the interval since the
// previous present on the monotonic host clock, publish the next frame's step, and update the movement
// factors from that measured interval. Runs on the presenting thread, which is the thread that runs the
// guest's getter, so no interleaving is possible between the readback and the publish; the atomic stores
// only order the two sides for a compiler that reorders.
static void fixed_present(uint64_t now_ns) {
    uint32_t seen1 = atomic_load_explicit(fixed_guest, memory_order_acquire);
    fixed_read1[fixed_read_slot(seen1)]++;
    atomic_store_explicit(fixed_guest, FIXED_NONE, memory_order_relaxed);
    uint32_t seen2 = atomic_load_explicit(fixed_guest2, memory_order_acquire);
    fixed_read2[fixed_read_slot(seen2)]++;
    atomic_store_explicit(fixed_guest2, FIXED_NONE, memory_order_relaxed);
    EngageFixedResult r = engage_fixed_advance(&fixed_clock, now_ns);
    fixed_wall_ns += r.elapsed_ns;
    fixed_due += r.due;
    fixed_discarded += r.discarded;
    if (r.gap) {
        fixed_gaps++;
        fixed_gap_ns += r.gap_ns;
    }
    // First present: keep the startup step of 1. Backwards or non-advancing clock: publish 0. Gap: publish 0.
    if (!r.baseline) fixed_step = (r.restarted || r.gap) ? 0u : r.step;
    atomic_store_explicit(fixed_pub, fixed_step, memory_order_release);
    fixed_sched += fixed_step;
    fixed_presents++;
    // The movement factors follow the measured interval that just elapsed, under the same gates as the
    // startup write; a baseline or restarted clock has no valid interval to measure.
    if (!r.baseline && !r.restarted) engage_motion_interval(r.elapsed_ns);
    if (fixed_presents < 120 || !timing_trace_on()) return;
    // The window is evidence only where the guest answered: a frame the getter never read says nothing about
    // what the guest consumed, so unread frames are counted apart instead of being folded into the zeros.
    double wall = (double)fixed_wall_ns * 1e-9;
    double gap_s = (double)fixed_gap_ns * 1e-9;
    float speed_delta = 0, accel_delta = 0;
    uint8_t *page = rt_patch_page();
    if (page) {
        memcpy(&speed_delta, page + 76, 4);
        memcpy(&accel_delta, page + 80, 4);
    }
    rt_log("engage fixed step: measured %.3f s wall over %u presents at %d Hz; scheduled %u steps published (60 Hz ticks), "
           "%u ticks due for that measured wall time, %u ticks discarded by the 2-tick cap, %u gaps totalling "
           "%.3f s measured; guest-observed +%d 0/1/2/unread %u/%u/%u/%u, +%d 0/1/2/unread %u/%u/%u/%u; "
           "movement factor in effect (scheduled, page +76/+80) speed %.4f accel %.4f",
           wall, fixed_presents, fixed_hz, fixed_sched, fixed_due, fixed_discarded, fixed_gaps, gap_s,
           FIXED_PAGE_GUEST, fixed_read1[0], fixed_read1[1], fixed_read1[2], fixed_read1[3],
           FIXED_PAGE_GUEST2, fixed_read2[0], fixed_read2[1], fixed_read2[2], fixed_read2[3],
           0.5 + speed_delta, 0.25 + accel_delta);
    fixed_presents = fixed_sched = fixed_due = fixed_discarded = fixed_gaps = 0;
    fixed_wall_ns = fixed_gap_ns = 0;
    memset(fixed_read1, 0, sizeof fixed_read1);
    memset(fixed_read2, 0, sizeof fixed_read2);
}

// The set exists and the switch asked for it, or the set is off and the game's getter code runs unchanged.
static void fixed_init(void) {
    if (!RT_ENGAGE) return;
    if (fixed_set == -2) fixed_set = rt_patch_set("engage_fixed");
    if (fixed_set < 0) return;   // a table without the set has no page offsets to trust
    const char *opt = getenv("ENGAGE_FIXED_TEST"), *vsync = getenv("ENGAGE_VSYNC_TEST");
    int hz = engage_experimental_hz();
    int source = engage_hz_source();
    const char *why = NULL;
    if (opt && !strcmp(opt, "0")) why = "ENGAGE_FIXED_TEST=0";
    else if (source == ENGAGE_HZ_SOURCE_ENV && (!vsync || strcmp(vsync, "1"))) why = "ENGAGE_VSYNC_TEST is not 1";
    else if (hz != 90 && hz != 120) why = "the frame rate is not 90 or 120";
    if (why) {
        rt_patch_disable(fixed_set);   // before the guest starts, so the original code is what runs
        rt_log("frame rate: engage_fixed off (%s); the guest keeps its one-tick-per-frame count", why);
        return;
    }
    // The page is tested before the offsets are added: arithmetic on a NULL page is undefined, and the offsets are only
    // meaningful inside it.
    uint8_t *page = rt_patch_page();
    if (!page) {
        fixed_pub = fixed_guest = fixed_guest2 = NULL;
        rt_patch_disable(fixed_set);
        rt_log("frame rate: engage_fixed off (no patch page); the guest keeps its one-tick-per-frame count");
        return;
    }
    fixed_pub = (_Atomic uint32_t *)(page + FIXED_PAGE_STEP);
    fixed_guest = (_Atomic uint32_t *)(page + FIXED_PAGE_GUEST);
    fixed_guest2 = (_Atomic uint32_t *)(page + FIXED_PAGE_GUEST2);
    fixed_on = 1;
    fixed_hz = hz;
    memset(&fixed_clock, 0, sizeof fixed_clock);
    fixed_step = 1;   // the frame before the first present is 1 at both rates; the first present keeps it
    atomic_store_explicit(fixed_guest, FIXED_NONE, memory_order_relaxed);
    atomic_store_explicit(fixed_guest2, FIXED_NONE, memory_order_relaxed);
    atomic_store_explicit(fixed_pub, fixed_step, memory_order_release);
    fixed_presents = fixed_sched = fixed_due = fixed_discarded = fixed_gaps = 0;
    fixed_wall_ns = fixed_gap_ns = 0;
    memset(fixed_read1, 0, sizeof fixed_read1);
    memset(fixed_read2, 0, sizeof fixed_read2);
    // The table row defaults to off, so a build without this host code leaves the getter alone; the decision above is
    // what switches it on, and it happens before the guest starts either way.
    rt_patch_switch(fixed_set, 1);
    rt_log("frame rate: engage_fixed on, elapsed host time advances 60 ticks/s, at most 2 per frame "
           "(page +%d step, +%d/+%d guest readback), %d Hz target, %s (experimental, not a release setting)",
           FIXED_PAGE_STEP, FIXED_PAGE_GUEST, FIXED_PAGE_GUEST2, fixed_hz, engage_hz_source_name(source));
}

static int limit_parse(void) {
    const char *e = cfg_get("TOTK_FPS_LIMIT"), *old = cfg_get("TOTK_FPS60");
    if (!e || !*e) return old && !strcmp(old, "0") ? 30 : 60;
    if (!strcmp(e, "display")) return 0;
    char *end;
    long n = strtol(e, &end, 10);
    if (!*end && n >= LIMIT_MIN_HZ && n <= LIMIT_MAX_HZ) return (int)n;
    rt_log("frame rate: TOTK_FPS_LIMIT=%s is not 30..360 or display; 60", e);
    return 60;
}

static void frame_limit_live(void) {
    // Engage caches Unity's vsync count in scene logic; change both timing and pacing only at startup.
    if (RT_ENGAGE && limit_read) return;
    unsigned v = cfg_version();
    if (limit_read && v == limit_seen) return;
    limit_read = 1;
    limit_seen = v;
    int hz = limit_parse();
    if (RT_ENGAGE) {
        // The shipped Engage selection is 30 or 60; a startup selection of 90 or 120 turns on the experimental path by
        // itself (no environment variable). ENGAGE_EXPERIMENTAL_FPS still raises a 60 selection for tests and A/B runs,
        // while an explicit 30 keeps its original timing. The set fps60 stays on for every rate of 60 or above.
        if (hz == 90 || hz == 120) {
            limit_from_setting = 1;
        } else {
            hz = hz == 30 ? 30 : 60;
            if (hz == 60 && experimental_switch()) {
                hz = experimental_switch();
                limit_from_setting = 0;
            }
        }
    }
    if (hz == limit_hz) return;
    limit_hz = hz;
    if (fps60_set == -2) fps60_set = rt_patch_set("fps60");
    if (fps60_set >= 0) rt_patch_switch(fps60_set, hz != 30);
    if (!RT_ENGAGE && (hz > 60 || hz == 0) && !step_word)
        rt_log("frame rate: limits above 60 need the real-time step (TOTK_REALTIME=1); 60 fps");
    else if (RT_ENGAGE && hz > 60)
        rt_log("frame rate: experimental pacer cap %d fps, %s; the guest's Unity clock is unchanged", hz,
               engage_hz_source_name(limit_from_setting ? ENGAGE_HZ_SOURCE_SETTING : ENGAGE_HZ_SOURCE_ENV));
    else if (hz) rt_log("frame rate: limit %d fps", hz);
    else if (gfx_window_refresh_hz() > 0) rt_log("frame rate: limit at the monitor's refresh rate (%.3f Hz now)", gfx_window_refresh_hz());
    else rt_log("frame rate: limit at the monitor's refresh rate (60 until the window measures it)");
}

int frame_step_realtime(void) {
    if (step_word) return 1;
    // Engage has no patch page, so this is only "the pacer ignores the guest's present interval", which is exactly what
    // the experimental cap needs: Unity keeps the clock it started with and the pacer alone decides how often a frame
    // goes out. A 30 fps selection keeps the shipped whole-vsync pacing, so only a rate above 60 answers 1 here.
    if (!RT_ENGAGE || !engage_experimental_hz()) return 0;
    frame_limit_live();
    return limit_hz > 60;
}

uint64_t frame_step_cap_ns(void) {
    frame_limit_live();
    double hz = limit_hz ? limit_hz : gfx_window_refresh_hz();
    if (hz < LIMIT_MIN_HZ) hz = 60;   // display rate unknown (no window yet)
    if (hz > LIMIT_MAX_HZ) hz = LIMIT_MAX_HZ;
    return (uint64_t)(1e9 / hz + 0.5);
}

// The frame rate the limit gives, for the performance overlay: the setting, the monitor's rate for "display", 60 at
// most without the real-time step; 0 before the first frame read the setting. Engage has no real-time step but its
// experimental cap is a pacer rate the overlay should show, so the 60 clamp is TotK-only.
double frame_step_limit_hz(void) {
    int hz = limit_hz;
    if (hz < 0) return 0;
    double r = hz ? hz : gfx_window_refresh_hz();
    if (r < LIMIT_MIN_HZ) r = 60;
    if (!RT_ENGAGE && !step_word && r > 60) return 60;
    return r > LIMIT_MAX_HZ ? LIMIT_MAX_HZ : r;
}

// ---- TOTK_TRACE=perf speed lines
static uint64_t win_t0, win_frames, win_hist[4];   // win_hist: frames by present interval 1, 2, 3+ ([0] unused)
static double win_game;
static int probe = -1;
static float last_pos[3];
static uint64_t last_pos_ns;

static int read_guest(uint64_t a, void *out, size_t n) { return a && plat_mem_read(a, out, n); }
static uint64_t read_ptr(uint64_t a) {
    uint64_t p = 0;
    return read_guest(a, &p, 8) ? p : 0;
}
// 1.2.1: [main+0x4728538] (1.1.1: [main+0x4630a68], 1.4.3: [main+0x3add238]) +0x1e8 scene, its component 13 lists the
// resident actors; the one named "Player" has its position at +0x2b4 (MacNativeGames world_survey.c, game_version.h
// TOTK_GAME_V121/V143). The 1.1.1 slot was measured from its own dereference chain: 181 scene accesses in that build
// read it, and one of them reproduces this walk (the 14-component check, component 13, the 0x70 stride and the name
// compare) instruction for instruction.
static int player_pos(float xyz[3]) {
    if (RT_ENGAGE) return 0;
    uint64_t module = read_ptr(MOD_MAIN_BASE + (RT_V143 ? 0x3add238 : RT_V111 ? 0x4630a68 : 0x4728538)),
             scene = module ? read_ptr(module + 0x1e8) : 0;
    int32_t count = 0;
    if (!scene || !read_guest(scene + 0x50, &count, 4) || count < 14 || count > 256) return 0;
    uint64_t comps = read_ptr(scene + 0x58), resident = comps ? read_ptr(comps + 13 * 8) : 0;
    if (!resident || !read_guest(resident + 0x20, &count, 4) || count < 1 || count > 64) return 0;
    uint64_t links = read_ptr(resident + 0x28);
    for (int i = 0; links && i < count; i++) {
        uint64_t data = read_ptr(links + (uint64_t)i * 0x70 + 8), actor = data ? read_ptr(data + 0x40) : 0;
        uint64_t name = actor ? read_ptr(actor + 0x218) : 0;
        char text[7];
        if (name && read_guest(name, text, 7) && !memcmp(text, "Player", 7))
            return read_guest(actor + 0x2b4, xyz, 12) && isfinite(xyz[0]) && isfinite(xyz[2]);
    }
    return 0;
}

static void speed_report(uint64_t now, double step, int interval) {
    if (!win_t0) {
        win_t0 = now;
        return;
    }
    win_frames++;
    win_game += step;
    win_hist[interval < 1 ? 1 : interval > 3 ? 3 : interval]++;
    if (win_frames < 120) return;
    if (probe < 0) {
        const char *e = cfg_get("TOTK_SPEED_PROBE");
        probe = e && !strcmp(e, "1");
    }
    double wall = (double)(now - win_t0) * 1e-9;
    char pos[160] = "";
    float p[3];
    if (probe && player_pos(p)) {
        double d = last_pos_ns ? hypot(p[0] - last_pos[0], p[2] - last_pos[2]) : 0,
               s = last_pos_ns ? (double)(now - last_pos_ns) * 1e-9 : 0;
        snprintf(pos, sizeof pos, "; player %.1f %.1f %.1f, %.2f m in %.3f s = %.2f m/s", p[0], p[1], p[2], d, s,
                 s > 0 ? d / s : 0);
        memcpy(last_pos, p, sizeof p);
        last_pos_ns = now;
    }
    if (step_word)
        rt_log("fps: %llu frames in %.3f s (%.1f fps), %.3f s game stepped, speed %.3f; interval 1/2/3+ %llu/%llu/%llu%s",
               (unsigned long long)win_frames, wall, (double)win_frames / wall, win_game, win_game / wall,
               (unsigned long long)win_hist[1], (unsigned long long)win_hist[2], (unsigned long long)win_hist[3], pos);
    else
        rt_log("fps: %llu frames in %.3f s (%.1f fps), whole-vsync steps; interval 1/2/3+ %llu/%llu/%llu%s",
               (unsigned long long)win_frames, wall, (double)win_frames / wall, (unsigned long long)win_hist[1],
               (unsigned long long)win_hist[2], (unsigned long long)win_hist[3], pos);
    win_t0 = now;
    win_frames = 0;
    win_game = 0;
    memset(win_hist, 0, sizeof win_hist);
}

static _Atomic int64_t world_us = -1;
static _Atomic uint64_t game_us;   // game time stepped since the first present (frame_step_ticks)
static uint64_t presents;

int64_t frame_step_world_us(void) { return atomic_load_explicit(&world_us, memory_order_relaxed); }
uint64_t frame_step_ticks(void) { return atomic_load_explicit(&game_us, memory_order_relaxed) * 60 / 1000000; }

static void world_clock(double dt, double step, double fixed_s) {
    presents++;
    int64_t w = atomic_load_explicit(&world_us, memory_order_relaxed);
    if (w < 0 && RT_ENGAGE) {
        atomic_store_explicit(&world_us, 0, memory_order_relaxed);
        return;
    }
    if (w < 0) {
        float p[3];
        if (!player_pos(p) || fabsf(p[0]) + fabsf(p[2]) < 1.0f) return;   // a few guest reads, until the load ends
        rt_log("frame step: world clock starts at present %llu, %.2f s after the guest started (the player at %.1f %.1f %.1f)",
               (unsigned long long)presents, rt_guest_start_ns ? (kern_now_ns() - rt_guest_start_ns) / 1e9 : 0.0, p[0],
               p[1], p[2]);
        atomic_store_explicit(&world_us, 0, memory_order_relaxed);
        return;
    }
    // With the Engage fixed step the game advanced exactly the scheduled ticks, not the frame's display spacing, so the
    // clock scripted input runs on follows those; the display spacing stands in only where no step is published.
    if (fixed_s >= 0) step = fixed_s;
    else if (!step_word) step = dt > STEP_MAX_S ? STEP_MAX_S : dt;   // whole-vsync steps: the display time stands in
    atomic_store_explicit(&world_us, w + (int64_t)(step * 1e6 + 0.5), memory_order_relaxed);
}

void frame_step_present(uint64_t display_ns, int interval) {
    frame_limit_live();
    double step = 0, dt = last_ns ? (double)(display_ns - last_ns) * 1e-9 : 0;
    if (step_word && last_ns) {
        if (dt > STEP_RESET_S || dt < 0.001) {
            sample_count = sample_next = 0;
        } else {
            if (dt > STEP_MAX_S) dt = STEP_MAX_S;
            samples[sample_next++ % STEP_SAMPLES] = dt;
            if (sample_count < STEP_SAMPLES) sample_count++;
            double sum = 0;
            for (unsigned i = 0; i < sample_count; i++) sum += samples[i];
            step = sum / sample_count;
            step_store((float)step);
        }
    }
    last_ns = display_ns;
    // The game clock of untimed script lines: what the game stepped this frame, the patch page's step with the
    // real-time step (kept through a reset), whole vsyncs without it. With the Engage fixed step the frame's step is
    // the one this file scheduled, not the interval the guest's present carries: at 90 or 120 presents per second that
    // interval still says 1, and counting it would run scripted input 1.5 or 2 times too fast.
    double game = fixed_on ? (double)fixed_step / 60.0 : step_word ? step_now : (interval > 0 ? interval : 1) / 60.0;
    atomic_store_explicit(&game_us, atomic_load_explicit(&game_us, memory_order_relaxed) + (uint64_t)(game * 1e6 + 0.5),
                          memory_order_relaxed);
    world_clock(dt, step, fixed_on ? (double)fixed_step / 60.0 : -1.0);
    int used_tick = fixed_on ? (int)fixed_step : -1;   // the step the frame that just ran consumed
    if (fixed_on) fixed_present(kern_now_ns());   // after the step the frame used: collect the guest's readback, publish the next
    if (RT_ENGAGE && timing_trace_on()) timing_report(display_ns, interval, used_tick);
    if (rt_trace & RT_TRACE_PERF) speed_report(display_ns, step, interval);
}
