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

#endif
