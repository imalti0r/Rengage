# Engage timing probes and the experimental high-refresh cap

Status: experimental. A frame-rate limit of 90 or 120 FPS is offered in the in-game menu
and the launcher as an option marked experimental; 30 and 60 are unchanged and nothing
here changes a default run. Beyond the measurements recorded below, no claim about
gameplay timing at 90 or 120 fps is made — see "What is missing" before treating any
number below as evidence.

## What the shipped runtime does

Engage keeps Unity's own clock. The port's frame-rate patch table
(`recomp/patches-engage-v200.txt`, set `fps60`) only makes Unity store a vsync count of
1, so the game's `GameTime.VsyncFixedCount` readers advance one 60 Hz tick per frame.
The host never writes a frame step for Engage unless the fixed step below is on:
`frame_step_init` in `runtime/frame_rate.c` returns before the patch-page step, and
`frame_step_realtime` is 0 for Engage unless the experimental cap below is on.

So on Engage the host controls one thing only: the pacer in `runtime/nvn_api_obj.c`
(`present_period`), which decides when the presented image is scheduled relative to the
previous one. With the real-time step off it holds each frame to `interval / 60 s`.

That is why the normal selection is 30 or 60 and nothing else: the guest's clock and the
pacer have to agree, and only the 30/60 patch pair is guarded by build ID and expected
instruction bytes.

## ENGAGE_TIMING_TRACE=1

Set the environment variable to `1` and the port logs one line per 120 presents, on the
presenting guest thread, from `timing_report` in `runtime/frame_rate.c`:

```
engage timing: measured 120 presents in 1.012 s (117.6 fps), host spacing mean 8.50 ms
<8/8-12/12-18/18-25/25+ 0/118/0/0/1, pacer scheduled 0.992 s; estimated guest step
2.000 s (1.977 s per wall s) from present interval 1
```

With the fixed step on the same line says `scheduled guest step 1.333 s (1.008 s per wall
s) from scheduled steps, last 0` instead.

The boundary is `frame_step_present`, called from `nvnQueuePresentTexture` with the
display time the pacer scheduled and the window's present interval. That is a real
observed boundary: it runs once per present, on the guest thread, with both values
already computed by code that ships in a normal run.

Measured (host facts, usable as evidence):

- presents counted at that boundary;
- host time (`kern_now_ns`) at the first and last present of the window, and the spacing
  between consecutive presents, bucketed at 8/12/18/25 ms;
- the pacer's own scheduled span between the window's first and last display time;
- with the fixed step on, the step the host scheduled for each frame — the line then says
  `scheduled guest step` and `from scheduled steps, last N`.

Estimated (not evidence):

- "guest step" — with the fixed step off, the sum of the present intervals divided by 60.
  It is what the shipped controller asks for, not what Unity's clock actually advanced. It
  is labelled `estimated` in the line and it must not be quoted as measured game speed.
  With the fixed step on the same field is a scheduled count instead, and the separate
  `engage fixed step` line reports what the guest answered (see below).

The window counts its first present and reuses the closing present as the next window's
first, so no present is counted twice or dropped. A display time or host time that goes
backwards restarts the window instead of producing a negative interval. Nothing is
allocated and the switch is read once, so a run without the variable pays one cached
integer test per present.

### Foreground attribution in `nvn_api_obj.c`

With `ENGAGE_TIMING_TRACE=1` and the experimental cap on (`engage_experimental_hz() > 0`),
`nvnQueuePresentTexture` also calls `engage_timing_present` once per present. It logs the
same 120-present window from the host's side:

```
engage experimental timing: measured 120 presents in 1.012 s (117.6 fps); foreground
first 1 last 1, 0 transitions; requested present period 8.333 ms; guest present interval
1; acquire wait avg 0.500 ms; vsync ticks 120; GPU busy 0.000 ms/frame
```

Those numbers are: presents and wall time measured at the present call; the foreground
state returned by `gfx_window_foreground()` at the first and last present of the window
and the number of transitions seen inside it; the requested present period (the pacer
period for the experimental rate); the guest's present interval; the average wait in
`nvnWindowAcquireTexture` until the image's slot is free; the vsync ticks elapsed; and
the GPU busy time per frame, or `unavailable` when `perf_gpu_busy_total()` reports no
sample. Every foreground transition inside a trace window also prints its own line:

```
engage experimental timing: foreground 1 -> 0 at 123456789012 ns
```

`gfx_window_foreground()` in `runtime/gfx_present.c` calls `wsys_foreground()`, which on
Windows (`runtime/gfx_window_win.c`) answers `GetForegroundWindow() == g_hwnd`: whether
the window really owns the foreground. That is deliberately not the same question as
`gfx_window_focused()` / `WM_ACTIVATEAPP`, which only sets the focus flag the guest sees
through `gfx_window_focus_changed` and does not answer whether another window owns the
desktop foreground. The GPU driver is known to cap background applications at 30 FPS,
so a 90 or 120 target that measures 30 FPS in the trace needs the foreground state beside
it before the rate is attributed to the guest.

## Selecting 90 or 120 FPS

Engage-only, startup-only. A frame-rate limit of 90 or 120 is now a selectable option, and it
enables the whole experimental path by itself: the pacer cap, the guest vsync event rate, the
fixed step and the movement deltas. Three ways to set it, all the same key:

- in-game menu: Game tab, Frame rate limit (marked experimental);
- launcher: Frame rate limit (marked experimental);
- `engage.ini`: `fps_limit = 90` or `120` in `[frame rate]`, or `TOTK_FPS_LIMIT=90` / `120`.

| Selection (`TOTK_FPS_LIMIT` / menu) | `ENGAGE_EXPERIMENTAL_FPS` | Cap | Fixed step, guest vsync event, movement deltas |
| --- | --- | --- | --- |
| 30 | anything | 30, unchanged | off, as before |
| 60, unset, `display`, out of range | unset or empty | 60, unchanged | off, as before |
| 60, unset, `display`, out of range | `90` | 90 | on (needs `ENGAGE_VSYNC_TEST=1`, the test path) |
| 60, unset, `display`, out of range | `120` | 120 | on (needs `ENGAGE_VSYNC_TEST=1`, the test path) |
| 90 or 120 | not needed | 90 or 120 | on |
| any | any other value | 60, with a log line | off, as before |

A 30 or 60 selection is exactly as it was: no `engage_fixed` set, no patch-page writes, a
60 Hz guest vsync event. `ENGAGE_FIXED_TEST=0` still switches the fixed step off whatever the
source of the rate, for an A/B run against the shipped one-tick-per-frame path.
`engage_experimental_hz` (declared in `runtime/host.h`) returns the rate in effect when it is
90 or 120 — from the setting or from the switch — and 0 otherwise; TotK never reads it.

The reason for startup-only is in the code already: Engage caches Unity's vsync count in
scene logic, so changing timing mid-session would leave the guest's clock and the pacer on
different periods. A change made after the first frame is therefore ignored, and the log
says "restart to change".

At 90 or 120 the pacer stops following the guest's interval (`present_period` returns
`frame_step_cap_ns`), so the frame rate is whatever the guest can produce up to that cap.
The pacer cap alone does not make Engage run at game speed 90 or 120; the fixed step
below is what does.

`ENGAGE_EXPERIMENTAL_FPS` and `ENGAGE_VSYNC_TEST` remain as they were, for tests and A/B
runs: the first raises a 60 selection to 90 or 120, the second is required for that
environment-driven path. A selected 90 or 120 needs neither.

## The Engage fixed step (`engage_fixed`)

At 90 or 120 presents per second the guest must still advance 60 ticks per second of
frames, so a count of one tick per frame would run the game 1.5 or 2 times too fast. The
patch set `engage_fixed` replaces the getter that reports the fixed count, and
`runtime/frame_rate.c` decides the value it returns, once per present.

The guest facts, as the patch table comment now states them: IL2CPP method 61124 is
`App.GameTime.get_VsyncFixedCount` (metadata token `0x06002d15`) and has 97 direct
callers; its tail branch at `main+0x0250cfb4` is one of the two patched sites. Method 61125
is `get_VsyncFixedTime` (token `0x06002d16`), has two real callers, and calls the count
getter at `main+0x0250d010`, the second patched site. Native Engage only ever sets a
fixed count of 0, 1 or 2 (its 30 FPS mode passes 2), which is why the published step is
capped at 2.

Page layout (the contract between the two halves; bytes 0..75 stay as the other sets
left them):

| Offset | Size | Writer | Meaning |
| --- | --- | --- | --- |
| +76 | float | host, per present | speed and turn-rate delta (`per - 0.5`) added by the `fps60` sites |
| +80 | float | host, per present | acceleration delta (`per^2 - 0.25`) added by the `fps60` sites |
| +84 | uint32 | host, per present | the step the next frame consumes: 0, 1 or 2 60 Hz ticks |
| +88 | uint32 | guest tail-branch site | what that site returned; the host resets it to `0xffffffff` per present |
| +120 | uint32 | guest call site | what that site returned; the host resets it to `0xffffffff` per present |

Bytes 0..75 stay as the other sets left them (+0/+4/+8 the TotK step, +16..+75 the
resolution sets). +76/+80 are written per present by `engage_motion_interval` from the
measured interval: `per = 30 * dt`, clamped to `[30/240, 1]`, then `speed = per - 0.5` and
`accel = per^2 - 0.25`, under the same gates as the startup write in `engage_motion_init`
(the `engage_motion` set is present, and the rate in effect is 90 or 120). A baseline or
restarted clock has no valid interval and skips this write. At 30 FPS measured, `per` is 1
and the deltas make the sites restore the 30 Hz constants, so a 90 or 120 target that
actually runs at 30 FPS keeps the 30 Hz movement scale.

The step decision follows the monotonic host clock read with `kern_now_ns()` in
`frame_step_present`, not the present count and not the display slot. Each present
measures the interval since the previous one and publishes the whole 60 Hz ticks due for
the interval that just elapsed, at most 2 per frame because native Engage only ever sets
a fixed count of 0, 1 or 2; the fractional remainder is carried so the tick total stays
tied to elapsed time rather than present count. Ticks due beyond 2 are capped at 2 and
the excess is counted as discarded, which limits a sustained 20 FPS to 40 ticks per wall
second (2 per present rather than the 60 due). An interval longer than 250 ms is a gap
(pause or loading) that publishes 0 and drops the remainder. A backwards or
non-advancing clock restarts the baseline and publishes 0. The first present only
establishes the baseline and keeps the step published before it (1). It runs once per
present in `fixed_present`, never per getter read, so a getter that runs several times in
one frame sees the same number every time.

Before each decision `fixed_present` collects what the guest wrote at +88 and +120 and
resets both to `0xffffffff`; a readback is classified as 0, 1, 2 or unread (anything else,
including the sentinel, means the site did not answer that frame) and the four counts are
kept separately for each site, never folding unread frames into the zeros.

`ENGAGE_TIMING_TRACE=1` also logs, per 120 presents, the `engage fixed step` line:

```
engage fixed step: measured 1.333 s wall over 120 presents at 90 Hz; scheduled 80
steps published (60 Hz ticks), 80 ticks due for that measured wall time, 0 ticks
discarded by the 2-tick cap, 0 gaps totalling 0.000 s measured; guest-observed +88
0/1/2/unread 40/80/0/0, +120 0/1/2/unread 40/80/0/0; movement factor in effect
(scheduled, page +76/+80) speed 0.3333 accel 0.1111
```

`measured ... wall` and the scheduled/due/discarded/gap counts are host facts. The
`guest-observed` 0/1/2/unread counts for +88 and +120 are the guest's own readbacks, so
they are the numbers that show whether the guest really ran the patched sites. `unread`
counts frames a site did not answer on and is never folded into zero.

### When it is on

All of the following, decided once in `fixed_init` before the first frame:

1. the build is Engage and its patch table has the `engage_fixed` set;
2. the rate in effect is 90 or 120 — selected as the frame-rate limit, or raised from a
   60 selection by `ENGAGE_EXPERIMENTAL_FPS` together with `ENGAGE_VSYNC_TEST=1`;
3. `ENGAGE_FIXED_TEST` is not `0`;
4. the patch page exists.

Anything else switches the set off, which leaves the game's own getter code running: a
normal 30/60 run, a TotK run, a table without the set, and an A/B run with
`ENGAGE_FIXED_TEST=0` are all unchanged. `ENGAGE_FIXED_TEST=0` exists because the
comparison against the shipped one-tick-per-frame path is the only way to tell a timing
fix from a coincidence.

The generic Unity `fps60` path is untouched: `engage_fixed` is a separate set with its
own sites, so the 30/60 pair keeps the code and the coefficients it shipped with.
Scripted input follows the schedule too: with the set on, `frame_step_ticks` and the
world clock advance by the scheduled step, not by the present interval, which still says
1 at those rates.

### What is still missing

Both getter sites now exist in `recomp/patches-engage-v200.txt` (tail branch
`main+0x0250cfb4` and call site `main+0x0250d010`), +76/+80 follow the measured
interval, and the rebuilt pair has been run in the game (see "Game runs"). What has not
happened yet:

- a real 30 FPS slowdown in a game run with this build: the driver's background cap, which
  produced the exact 33.33 ms presents of the earlier logs, was turned off after these runs;
- physics, combat, cutscenes, audio sync and long sessions are unverified.

90 and 120 are offered in the in-game menu and in the launcher as experimental options
because the user asked for them; every item above is stated in their descriptions.

## What is missing before this can be released

The probes above are all the host can observe without touching the guest. The items
below are what stands between the current experimental state and any release claim:

1. **A real 30 FPS slowdown in a game run.** The rebuilt runtime has been run at steady 60,
   90 and 120 FPS and through a foreground cycle (see "Game runs"). What is missing is an
   actual rate that drops to 30 FPS while a 90 or 120 target is selected: the driver's
   background cap was the only observed source of that, and it was turned off after those
   runs. The host decision for that case has only the synthetic clock behind it.
2. **The frame-counted gameplay paths at a rate other than 30/60.** The `fps60` set
   halves speed and turn rate and quarters acceleration for
   `HubPlayerController.Tick`/`Persistent`. +76/+80 now scale those deltas from the
   measured interval, but physics, combat and animation normalization have not been
   verified at 90 or 120.
3. **A guard for the rate itself.** The switch accepts only 90 and 120 to keep it out of
   the normal 30/60 pair, but there is no instruction-level check that Unity's internal
   tick length still matches the pacer at those rates.
4. **Combat and cutscene timing.** Even the 60 fps work has only an exploration-movement
   measurement behind it. Attack cutscenes, battle flow and movies have not been timed at
   any rate, and a pacer change is exactly the kind of change that would expose them.
5. **Long-session stability, audio sync and physics.** No run at 90 or 120 fps has been
   observed for more than 30 seconds of game clock, so allocation, GC and audio
   interaction at those rates are unmeasured.

Until these are satisfied, 90 and 120 stay marked experimental in the menu and the
launcher, and their descriptions say so. `ENGAGE_EXPERIMENTAL_FPS` remains a test switch
for the environment-driven path; the setting-driven option needs no environment variable.

## Verification performed

Compiled and run on this checkout:

- `python -m unittest discover -s tests -p "engage_*test.py"` runs 174 Engage tests:
  all pass, 4 skipped.
- `runtime/frame_rate.c` compiles clean at `-O2 -Wall -Wextra` against `runtime/host.h`
  (covered by the schedule test harness and prior checks).
- `tests/engage_framerate_test.py` covers `30/60/144/display/unset/invalid` and the
  30↔60 restart behaviour, so the new switch is proven not to disturb any of them.
- An independent harness that links the real `runtime/frame_rate.c` with a fake monotonic
  clock measured, over ten wall seconds: 600 ticks at 60 FPS, 601 at 90, 601 at 120, 598
  at 30, 599 at 45, 601 for 90→30→90 and for 120→30→120, 238 for a four-second 30 FPS
  segment, 36001 over ten minutes at 120 FPS, and 398 at a sustained 20 FPS (the
  documented 2-tick cap). The old present-count schedule measured 200 ticks in ten
  seconds at 30 FPS.

Say plainly what these numbers mean: they are host decisions from a synthetic clock and
the real host code, not Unity behaviour and not a game run.

Not performed here: no game run is recorded in this section. The in-game evidence is in
"Game runs" below; it was produced with a private copy of the game and is not part of this
checkout.

## Verification of the fixed step

`tests/engage_schedule_test.py` compiles the real `runtime/frame_rate.c` against stubs for
the settings reader, the patch sets, the patch page and the host clock, and simulates the
guest in the order the port sees it: the getter reads +84, then `frame_step_present`
collects the +88 and +120 readbacks and publishes the next frame. It verifies the steady
and changing cadences, the 250 ms gap, zero and backwards clock samples, multiple getter
reads per frame seeing one number, +88 and +120 reset to `0xffffffff` after every present,
the movement deltas at 30 FPS and the trace line format.

What a pass means: the host publishes the right sequence and reads the guest's answer on
its own simulated guest. What it cannot mean: that the guest's getter sites exist in the
running build, that Unity's own clock follows them, or that gameplay is correct at 90 or
120 — none of that is exercised here. "Game runs" is where the real build was observed.

## Game runs

Two sets of trials, each from a copy of the same save, `--seconds 30` of game clock with
`free.txt` as the input script, and 480x270 screenshots of game time 26-30 s every 0.1 s. All
trials exited 0. The game clock is the host's world clock, which advances by the published
step; the host clock is `kern_now_ns()` logged at every timed script event. Rock movement is
the horizontal travel of a rock template tracked through the 41 frames of the 26-30 s
sequence.

### Environment-driven trials (compatibility `b048654b…`)

The first game runs with the rebuilt pair, the rate raised by `ENGAGE_EXPERIMENTAL_FPS` with
`ENGAGE_VSYNC_TEST=1`.

| Trial | Target | Presents per second | Game clock / host clock on intervals without a hitch | Stick hold: game / host | Rock movement | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| ref60 a, b, c | 60 | 60.0 | 0.995-1.006 | 800.0 / 800.0-800.2 ms | 156.0 px | reference |
| ref30 | 30 | 30.0 | 1.000-1.004 | 800.0 / 798.3 ms | 158.6 px (+1.6 %) | inside the gate |
| exp90 a, b, c | 90 | 90.0 | 1.000-1.019 | 800.0 / 799.7-800.0 ms | 157.6-158.6 px (+1.0 to +1.6 %) | inside the gate |
| exp120 a, b, c | 120 | 120.0 | 1.000-1.017 | 800.0 / 785.2-785.5 ms | 154.0-155.9 px (-0.1 to -1.3 %) | inside the gate |
| exp120focus4 | 120, foreground 0 -> 1 -> 0 -> 1 | 120.0 | 0.998-1.011 | 800.0 / 786.1 ms | 155.8 px (-0.1 %) | inside the gate, no burst |

The reference is the mean of the three 60 FPS runs.

### Setting-driven trials (compatibility `79cc8f3b…`)

The pair rebuilt with the menu and launcher options. The frame rate was written into
`engage.ini` by the launcher's own `write_settings`, and the run script removed
`TOTK_FPS_LIMIT`, `TOTK_FPS60`, `ENGAGE_EXPERIMENTAL_FPS`, `ENGAGE_VSYNC_TEST` and
`ENGAGE_FIXED_TEST` from the environment, so the setting alone decided everything.

| Trial | `fps_limit` | Presents per second | Host / game clock on intervals without a hitch | First event to stick start | Stick hold: game / host | Rock movement | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| set60 | 60 | 60.0 | 0.996-1.006 | 1.035 | 800.0 / 800.1 ms | 156.0 px | reference |
| set90 a, b | 90 | 90.0 | 1.000-1.011 | 1.039-1.040 | 800.0 / 800.0-800.2 ms | 157.6-158.6 px (+1.0 to +1.6 %) | inside the gate |
| set120 a, b | 120 | 120.0 | 1.000-1.017 | 1.041-1.042 | 800.0 / 794.6-794.9 ms | 154.7-156.9 px (-0.9 to +0.6 %) | inside the gate |
| set120menu | 120, menu open for seven pages | 120.0 | 1.000-1.002 | 1.043 | 800.0 / 785.6 ms | 156.8 px (+0.5 %) | inside the gate |

What the setting-driven runs show:

- **The setting alone turns the whole path on.** With `fps_limit = 120` the log says
  `experimental pacer cap 120 fps, from the frame-rate setting`,
  `engage_fixed on … 120 Hz target, from the frame-rate setting`,
  `exploration speed and turn rate 0.2500, acceleration 0.0625 per update` and
  `experimental guest vsync at 120 Hz (from the frame-rate setting)`; 90 gives the same lines
  with 90 and 0.3333 / 0.1111. With `fps_limit = 60` the log says `limit 60 fps`,
  `engage_fixed off (the frame rate is not 90 or 120)` and `native Unity timing`, and no guest
  vsync line: unchanged.
- **The schedule is the same as with the environment switch.** A steady 120 FPS window
  publishes 60 ticks per 120 presents in 1.000 s, a steady 90 FPS window 80 per 120 presents in
  1.333 s, with no discarded ticks and no gaps. Over a whole run the five fixed-step trials
  scheduled 1760-1771 ticks, discarded 65-67 and counted 8 gaps of 7.6-8.2 s, all of them in
  windows with a hitch: the first two windows after loading and one window with a 0.37 s gap.
- **The guest consumed the published step.** The tail-branch site answered in every window
  where the getter ran (for example 40 frames with 0 and 80 with 1 at 90 FPS), and the call
  site answered in 7-9 windows per run, 507-653 frames.
- **The menu shows the option.** A screenshot of the Game tab at `fps_limit = 120` shows
  `帧率上限 120 FPS（实验性）`, the after-restart note and the description with what is and is
  not verified. The launcher shows `120 FPS (experimental)` in its Frame rate limit row and
  `1920 × 1080 · 120 FPS (experimental)` on its Home page.
- **Movement is inside 2 %** of the 60 FPS reference in every trial, as in the first set.

What the runs show (both sets):

- **The game clock follows the host clock at every steady rate.** The ratio column is host
  time over game time between consecutive timed events, leaving out the intervals that
  contain a loading hitch (ratio above 1.02). The values above 1.01 are intervals with one
  50-60 ms frame, where the two-ticks-per-frame cap dropped 3-4 ticks; the trace counts them
  as discarded. Over the 21 s from the first event to the stick start, loading hitches
  included, the ratio is 1.035-1.036 at 60 and 1.039-1.043 at 90 and 120, so those runs are
  within 1 % of the 60 FPS reference. The stick hold is one interval of 48 ticks, and the
  accumulator's error stays within one tick (16.7 ms) of host time: 785-795 ms at 120 FPS is
  that bound, not a drift.
- **The guest consumed the published step.** In a steady 90 FPS window the tail-branch site
  answered 40 frames with 0 and 80 with 1, and the call site answered in every window where its
  two callers ran. Steps of 2 were read by both sites during slow startup windows.
- **The FixedUpdate drivers follow the published ticks, not the present rate.** SolverManager and
  GrounderFBBIK entries per published tick are 9.9/1.0 at 60, 9.9-10.0/1.0 at 90 and 9.8-10.0/1.0
  at 120, which is 590-600/59-60 entries per wall second at all three rates. These are instance
  counts, not simulation ticks, so the physics rate is still not established.
- **The foreground state is now measured.** The window did not own the foreground in most
  windows of the plain runs and still reached 90 and 120 FPS. In exp120focus4 the foreground
  changed 0 -> 1 -> 0 -> 1; the rate returned to 120 FPS with no catch-up burst.
- **Movement matches the 60 FPS reference inside 2 %**, and the native 30 FPS run differs by the
  same amount as the 90 FPS runs.

What the runs do not show:

- **A real 30 FPS slowdown with this build.** The driver's background cap was the only observed
  source of exact 33.33 ms presents, and it was turned off after these runs. CPU contention
  either ran the game below 30 FPS or froze it, so the 30 FPS case rests on the synthetic clock.
- **Speed below 30 FPS actual.** With the process on one logical processor (about 10 FPS) the new
  build needed 120 s of host time for 30 s of game clock and the old build 274.6 s. The new build
  is bounded by the two-ticks-per-frame cap, which covers an actual rate of 30 FPS and above.
- **A frozen process.** Under a 4 % job-object CPU cap the process froze for 0.3-0.5 s at a time;
  the 250 ms gap rule stopped the game clock during each freeze (54 ticks per 120 presents), as
  it does for a pause.
- **Physics, combat, cutscenes, audio sync, pause/resume, save/load and a 30-minute session.**
