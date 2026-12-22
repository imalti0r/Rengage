// Fixed-step host clock helpers for the Engage high-refresh experiment.
// This is a pure accumulator: it counts calculated ticks only and never advances guest simulation.
#ifndef ENGAGE_TIMING_H
#define ENGAGE_TIMING_H

#include <stdint.h>

typedef struct {
    uint64_t rem_ns;   // scaled fractional time, in hz * ns units modulo 1e9
} EngageClock;

// Returns whole ticks of hz due for elapsed_ns, capped at 4 per call. A single elapsed
// interval longer than 250 ms is a gap: it returns no ticks and drops the carried remainder,
// so a pause does not replay the backlog. A zero-initialized clock is a valid starting state.
static inline unsigned engage_clock_advance(EngageClock *clock, uint64_t elapsed_ns, unsigned hz) {
    if (!clock || !hz) return 0;
    if (elapsed_ns > 250000000ull) {
        clock->rem_ns = 0;
        return 0;
    }
    unsigned __int128 total = (unsigned __int128)clock->rem_ns + (unsigned __int128)elapsed_ns * hz;
    clock->rem_ns = (uint64_t)(total % 1000000000ull);
    uint64_t ticks = (uint64_t)(total / 1000000000ull);
    return ticks > 4 ? 4 : (unsigned)ticks;
}

// Fixed-step scheduler for the Engage high-refresh experiment: converts the host time
// between presents into whole 60 Hz ticks for the next frame, capped at two per frame
// (native Engage only ever publishes a fixed count of 0, 1 or 2). The carried remainder
// keeps the tick total tied to elapsed time rather than the present count, so a slower
// present rate still advances 60 ticks per second until the per-frame cap is reached.
// Zero-initialized is a valid starting state: the first call only starts the baseline.
// A zero-length or backwards clock sample restarts the baseline and publishes nothing.
// An interval longer than 250 ms is a gap (pause or loading): it publishes nothing and
// drops the carried remainder. Ticks due beyond the cap are counted as discarded.
#define ENGAGE_FIXED_MAX_STEP 2u
#define ENGAGE_FIXED_GAP_NS 250000000ull

typedef struct {
    int64_t rem_ns;     // carried fraction, in 60 * ns units, in [-5e8, 5e8)
    uint64_t last_ns;   // previous host clock sample
    int started;        // last_ns holds a valid baseline
} EngageFixedClock;

typedef struct {
    unsigned step;        // ticks to publish for the next frame: 0..2
    unsigned due;         // whole ticks due for the elapsed interval before the cap
    unsigned discarded;   // ticks due beyond the cap for this interval
    uint64_t elapsed_ns;  // measured interval between the last two samples
    uint64_t gap_ns;      // measured interval when gap is set
    int baseline;         // first sample: start the baseline and keep the published step
    int restarted;        // backwards or zero interval: restart the baseline, publish 0
    int gap;              // interval longer than 250 ms: publish 0 and clear the remainder
} EngageFixedResult;

static inline EngageFixedResult engage_fixed_advance(EngageFixedClock *clock, uint64_t now_ns) {
    EngageFixedResult r = {0};
    if (!clock) return r;
    if (!clock->started) {
        clock->started = 1;
        clock->last_ns = now_ns;
        clock->rem_ns = 0;
        r.baseline = 1;
        return r;
    }
    if (now_ns <= clock->last_ns) {
        clock->last_ns = now_ns;
        clock->rem_ns = 0;
        r.restarted = 1;
        return r;
    }
    uint64_t elapsed = now_ns - clock->last_ns;
    clock->last_ns = now_ns;
    r.elapsed_ns = elapsed;
    if (elapsed > ENGAGE_FIXED_GAP_NS) {
        clock->rem_ns = 0;
        r.gap = 1;
        r.gap_ns = elapsed;
        return r;
    }
    // Round to the nearest tick period so a 33,333,333 ns present at 30 FPS is one tick, not zero,
    // and the 15 ms/30 ms present cadences stay on 60 ticks per second of wall time.
    int64_t total = clock->rem_ns + (int64_t)(elapsed * 60u);
    int64_t ticks = total >= 0 ? (total + 500000000ll) / 1000000000ll : (total - 500000000ll) / 1000000000ll;
    if (ticks < 0) ticks = 0;
    clock->rem_ns = total - ticks * 1000000000ll;
    r.due = ticks > 0xffffffffll ? 0xffffffffu : (unsigned)ticks;
    if (ticks > (int64_t)ENGAGE_FIXED_MAX_STEP) {
        r.step = ENGAGE_FIXED_MAX_STEP;
        int64_t excess = ticks - (int64_t)ENGAGE_FIXED_MAX_STEP;
        r.discarded = excess > 0xffffffffll ? 0xffffffffu : (unsigned)excess;
    } else {
        r.step = (unsigned)ticks;
    }
    return r;
}

#endif
